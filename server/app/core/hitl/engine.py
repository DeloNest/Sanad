"""محرك الاعتماد البشري (HITL Engine) وفرض القواعد الأمنية R-01..R-06 بقفل SQLite ذري."""

import contextlib
import hashlib
import json
import os
import sys
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import append_audit_log
from app.core.hitl.preview import build_preview
from app.core.safety.dlp import dlp_scan
from app.core.safety.kill_switch import is_kill_switch_active
from app.core.ws.connection_manager import connection_manager
from app.db.models import Action, Device, Job
from app.tools.base import BaseTool

TEXT_ARG_KEYS = ("draft_text", "body", "message", "text", "action_detail", "content")


def canonical_json(data: Any) -> str:
    """تحويل البيانات إلى JSON معياري وثابت لحساب التجزئة (R-05)."""
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def compute_args_hash(data: Any) -> str:
    """حساب تجزئة وسائط الأداة SHA-256 لربط الموافقة بالمستلم والنص بدقة."""
    c_json = canonical_json(data)
    return hashlib.sha256(c_json.encode("utf-8")).hexdigest()


def _extract_primary_text(args_dict: dict[str, Any]) -> str:
    for key in TEXT_ARG_KEYS:
        val = args_dict.get(key)
        if isinstance(val, str) and val.strip():
            return val
    return ""


def _apply_edited_text(args_dict: dict[str, Any], edited_text: str) -> dict[str, Any]:
    updated = dict(args_dict)
    for key in TEXT_ARG_KEYS:
        if key in updated:
            updated[key] = edited_text
            return updated
    updated["text"] = edited_text
    return updated


class HITLEngine:
    """المحرك المركزي لإدارة دورة حياة الإجراءات والموافقات البشرية."""

    @staticmethod
    async def create_action(
        session: AsyncSession,
        device_id: str,
        tool: BaseTool,
        args_dict: dict[str, Any],
        origin_event_ids: list[str] | None = None,
        session_tainted: bool = True,
        extra_warnings: list[str] | None = None,
        recipient_info: dict[str, Any] | None = None,
        thread_context: list[dict[str, Any]] | None = None,
        risk_tier_override: int | None = None,
        conversation_id: str | None = None,
    ) -> Action:
        """إنشاء إجراء جديد في حالة PENDING_APPROVAL وبناء المعاينة وإرسال البطاقة."""
        now = datetime.now(UTC)
        now_iso = now.isoformat()
        effective_tier = max(tool.risk_tier, risk_tier_override or 0)

        # 1. فحص تسريب البيانات DLP على النص الفعلي وتطبيق الحجب على الوسائط قبل حساب التجزئة R-05
        raw_text = _extract_primary_text(args_dict)
        _, clean_text, dlp_warnings = dlp_scan(raw_text)
        sanitized_args = (
            _apply_edited_text(args_dict, clean_text)
            if raw_text and clean_text != raw_text
            else dict(args_dict)
        )
        all_warnings = (extra_warnings or []) + dlp_warnings

        # 2. حساب التجزئة الصارمة للوسائط المحجوبة R-05 (ما يراه المستخدم هو بالضبط ما سيُنفذ)
        args_hash = compute_args_hash(sanitized_args)

        # 3. بناء المعاينة البرمجية R-04
        preview_data = build_preview(
            title=f"طلب موافقة: {tool.description[:40]}",
            draft_text=clean_text or raw_text,
            recipient=recipient_info,
            thread_context=thread_context,
            warnings=all_warnings,
        )
        if conversation_id:
            preview_data["conversation_id"] = conversation_id

        # 4. تحديد الصلاحية (30 دقيقة للردود، 4 ساعات لغيرها)
        ttl_minutes = 30 if tool.executor == "device" else 240
        expires_at = (now + timedelta(minutes=ttl_minutes)).isoformat()

        action_id = f"act_{uuid.uuid4().hex[:16]}"
        idempotency_key = f"idem_{uuid.uuid4().hex[:16]}"

        db_executor = "device" if tool.executor == "device" else "server"
        action = Action(
            id=action_id,
            version=1,
            kind=tool.name,
            executor=db_executor,
            risk_tier=effective_tier,
            args_json=canonical_json(sanitized_args),
            args_hash=args_hash,
            preview_json=json.dumps(preview_data, ensure_ascii=False),
            origin_event_ids_json=json.dumps(origin_event_ids or []),
            tainted=1 if session_tainted else 0,
            warnings_json=json.dumps(all_warnings, ensure_ascii=False),
            status="PENDING_APPROVAL",
            idempotency_key=idempotency_key,
            created_at=now_iso,
            expires_at=expires_at,
        )
        session.add(action)
        await session.flush()

        await append_audit_log(
            session=session,
            actor="agent",
            event="action_drafted_pending_approval",
            ref_id=action.id,
            details={"kind": action.kind, "risk_tier": action.risk_tier, "args_hash": args_hash},
        )

        request_payload = {
            "action_id": action.id,
            "version": action.version,
            "kind": action.kind,
            "executor": action.executor,
            "risk_tier": action.risk_tier,
            "args_hash": action.args_hash,
            "expires_at": action.expires_at,
            "requires_biometric": (action.risk_tier == 3),
            "preview": preview_data,
        }
        await connection_manager.enqueue_and_send(
            session=session,
            device_id=device_id,
            msg_type="action_request",
            payload=request_payload,
        )
        # إرسال نسخة تفاعلية لبوت تيليجرام الموثوق إن كان مفعلاً (لا يعطّل التدفق الرئيسي أبداً)
        with contextlib.suppress(Exception):
            from app.core.channels.telegram_business import send_telegram_hitl_card

            await send_telegram_hitl_card(session, action, preview_data)
        return action

    @staticmethod
    async def process_decision(
        session: AsyncSession,
        device_id: str,
        action_id: str,
        version: int,
        args_hash: str,
        decision: str,  # APPROVE | REJECT
        edited_text: str | None = None,
        biometric_ok: bool = False,
    ) -> Action:
        """معالجة قرار المستخدم بقفل ذري في SQLite يمنع التنفيذ المزدوج (R-01..R-06)."""
        if await is_kill_switch_active(session):
            raise ValueError("النظام متوقف حالياً عبر زر الإيقاف الطارئ (R-17)")

        now = datetime.now(UTC)
        now_iso = now.isoformat()

        stmt = select(Action).where(Action.id == action_id)
        result = await session.execute(stmt)
        action = result.scalar_one_or_none()

        if not action:
            raise ValueError(f"Action '{action_id}' not found")

        if action.status != "PENDING_APPROVAL":
            raise ValueError(f"Action is not pending approval (current status: {action.status})")

        if action.expires_at < now_iso:
            await session.execute(
                update(Action)
                .where(Action.id == action_id, Action.status == "PENDING_APPROVAL")
                .values(status="EXPIRED")
            )
            await session.commit()
            raise ValueError("Action approval expired (R-05)")

        if action.version != version:
            raise ValueError(f"Version mismatch: expected {action.version}, got {version} (R-05)")

        if action.args_hash != args_hash:
            raise ValueError(
                "Arguments hash mismatch: action content was modified without review (R-05)"
            )

        if action.risk_tier == 3 and not biometric_ok:
            raise ValueError("Tier-3 actions strictly require biometric confirmation")

        # تحديد الحالة الانتقالية الذرية في SQLite (يمنع سباق الموافقة المزدوجة R-06)
        is_reject = decision.upper() == "REJECT"
        has_edit = (not is_reject) and (edited_text is not None and edited_text.strip() != "")
        next_status = "REJECTED" if is_reject else ("SUPERSEDED" if has_edit else "APPROVED")

        claim_res = await session.execute(
            update(Action)
            .where(
                Action.id == action_id,
                Action.status == "PENDING_APPROVAL",
                Action.version == version,
                Action.args_hash == args_hash,
            )
            .values(
                status=next_status,
                decided_at=now_iso,
                decided_by_device=device_id,
            )
        )
        if int(getattr(claim_res, "rowcount", 0) or 0) != 1:
            await session.rollback()
            raise ValueError("Action is no longer pending approval (concurrent decision R-06)")

        # تحديث الكائن في الذاكرة ليتطابق مع الصف المحجوز ذرياً
        action.status = next_status
        action.decided_at = now_iso
        action.decided_by_device = device_id

        if is_reject:
            await append_audit_log(
                session=session,
                actor=f"user:{device_id}",
                event="action_rejected",
                ref_id=action.id,
            )
            await session.commit()
            return action

        if has_edit and edited_text is not None:
            # فحص DLP على النص المعدّل وتحديث المعاينة وإعادة حساب التجزئة (R-05)
            _, clean_edited, dlp_warnings = dlp_scan(edited_text)
            old_args = json.loads(action.args_json)
            new_args = _apply_edited_text(old_args, clean_edited or edited_text)
            new_args_hash = compute_args_hash(new_args)

            old_preview = json.loads(action.preview_json) if action.preview_json else {}
            old_preview["draft_text"] = clean_edited or edited_text
            existing_warnings = json.loads(action.warnings_json) if action.warnings_json else []
            merged_warnings = list(dict.fromkeys(existing_warnings + dlp_warnings))
            old_preview["warnings"] = merged_warnings

            new_action = Action(
                id=f"act_{uuid.uuid4().hex[:16]}",
                version=action.version + 1,
                supersedes_id=action.id,
                kind=action.kind,
                executor=action.executor,
                risk_tier=action.risk_tier,
                args_json=canonical_json(new_args),
                args_hash=new_args_hash,
                preview_json=json.dumps(old_preview, ensure_ascii=False),
                origin_event_ids_json=action.origin_event_ids_json,
                tainted=action.tainted,
                warnings_json=json.dumps(merged_warnings, ensure_ascii=False),
                status="APPROVED",
                idempotency_key=f"idem_{uuid.uuid4().hex[:16]}",
                created_at=now_iso,
                expires_at=action.expires_at,
                decided_at=now_iso,
                decided_by_device=device_id,
            )
            session.add(new_action)
            await session.flush()
            # الحفاظ على ربط المهمة المجدولة بعد تعديل النص قبل الموافقة
            if action.kind == "schedule_message":
                await session.execute(
                    update(Job).where(Job.action_id == action.id).values(action_id=new_action.id)
                )
            target_action = new_action
        else:
            target_action = action

        # تحرير قفل الكتابة في SQLite قبل تنفيذ الإجراءات الخارجية (مثل المتصفح أو البريد)
        await session.commit()
        await HITLEngine._dispatch_execution(session, device_id, target_action)
        await session.commit()
        return target_action

    @staticmethod
    async def _dispatch_execution(session: AsyncSession, device_id: str, action: Action) -> None:
        """إرسال أمر التنفيذ للجهاز أو تنفيذه فعلياً على الخادم (بدون نجاح وهمي في الإنتاج)."""
        now_iso = datetime.now(UTC).isoformat()
        args_data = json.loads(action.args_json)

        # معالجة خاصة للرسائل المجدولة: تبقى APPROVED ويُحدث Job ليرسلها في موعدها
        if action.kind == "schedule_message":
            await session.execute(
                update(Job).where(Job.action_id == action.id).values(status="approved")
            )
            await append_audit_log(
                session=session,
                actor="server",
                event="scheduled_message_approved_for_dispatch",
                ref_id=action.id,
            )
            return

        if action.executor == "device":
            # إذا تمت الموافقة من الويب (web_owner)، نوجّه أمر التنفيذ للهاتف النشط المرتبط
            target_device_id = device_id
            if target_device_id == "web_owner":
                connected = [d for d in connection_manager.active_connections if d != "web_owner"]
                if connected:
                    target_device_id = connected[0]
                else:
                    dev_res = await session.execute(
                        select(Device.id)
                        .where(Device.revoked_at.is_(None))
                        .order_by(Device.last_seen_at.desc())
                        .limit(1)
                    )
                    fallback_dev = dev_res.scalar_one_or_none()
                    if fallback_dev:
                        target_device_id = fallback_dev

            action.status = "EXECUTING"
            exec_payload = {
                "action_id": action.id,
                "version": action.version,
                "kind": action.kind,
                "args": args_data,
            }
            await connection_manager.enqueue_and_send(
                session=session,
                device_id=target_device_id,
                msg_type="exec_command",
                payload=exec_payload,
            )
            await append_audit_log(
                session=session,
                actor="server",
                event="exec_command_dispatched_to_device",
                ref_id=action.id,
                details={"target_device_id": target_device_id},
            )
            return

        # تنفيذ أداة MCP الخارجية بعد الموافقة البشرية (Tier 2 / Tier 3)
        if action.kind == "mcp_invoke_tool":
            from app.core.mcp.client import mcp_client

            try:
                mcp_res = await mcp_client.call_tool(
                    session=session,
                    server_id=str(args_data.get("server_id", "")),
                    tool_name=str(args_data.get("tool_name", "")),
                    arguments=(
                        args_data.get("arguments")
                        if isinstance(args_data.get("arguments"), dict)
                        else {}
                    ),
                )
                action.status = "EXECUTED" if mcp_res.get("ok") else "FAILED"
                action.result_json = json.dumps(mcp_res, ensure_ascii=False)
            except Exception as e:  # noqa: BLE001
                action.status = "FAILED"
                action.result_json = json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False)
            action.executed_at = now_iso
            await append_audit_log(
                session=session,
                actor="server",
                event="mcp_tool_dispatched",
                ref_id=action.id,
                details={
                    "server_id": str(args_data.get("server_id", "")),
                    "tool_name": str(args_data.get("tool_name", "")),
                    "status": action.status,
                },
            )
            return

        # تنفيذ إنشاء موعد تقويم مع مدعوين بعد الموافقة البشرية والبصمة (Tier 3)
        if action.kind == "calendar_create":
            from app.tools.calendar import CalendarCreateArgs, persist_calendar_event

            try:
                cal_params = CalendarCreateArgs.model_validate(args_data)
                cal_res = await persist_calendar_event(session, device_id, cal_params)
                action.status = "EXECUTED"
                action.result_json = json.dumps({"ok": True, **cal_res}, ensure_ascii=False)
            except Exception as e:  # noqa: BLE001
                action.status = "FAILED"
                action.result_json = json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False)
            action.executed_at = now_iso
            await append_audit_log(
                session=session,
                actor="server",
                event="calendar_create_dispatched",
                ref_id=action.id,
                details={"status": action.status},
            )
            return

        # تنفيذ إرسال بريد إلكتروني عبر حسابات البريد المتعددة (IMAP/SMTP) أو متصفح سند الدائم (Gmail/Outlook) بعد الموافقة البشرية
        if action.executor == "email_multi" or action.kind in ("email_send", "gmail_send"):
            acc_id = str(args_data.get("account_id", ""))
            to_addr = str(args_data.get("to") or args_data.get("recipient") or "")
            subject = str(args_data.get("subject", ""))
            body_txt = str(args_data.get("body") or args_data.get("text") or "")
            try:
                from app.api.email_accounts import load_email_accounts, send_email_via_account
                from app.api.oauth_connect import get_valid_oauth_access_token, oauth_send_email
                from app.core.browser.service import browser_service

                if acc_id.startswith("oauth:"):
                    res = await oauth_send_email(
                        session=session,
                        provider=acc_id.split(":", 1)[1],
                        to_addr=to_addr,
                        subject=subject,
                        body=body_txt,
                    )
                else:
                    # فحص إذا كان OAuth2 رسمياً متصلاً أولاً (الأسرع والأكثر موثوقية)
                    oauth_prov = ""
                    if not acc_id.startswith("browser:"):
                        for p in ("google", "microsoft"):
                            if await get_valid_oauth_access_token(session, p):
                                oauth_prov = p
                                break
                    if oauth_prov:
                        res = await oauth_send_email(
                            session=session,
                            provider=oauth_prov,
                            to_addr=to_addr,
                            subject=subject,
                            body=body_txt,
                        )
                    else:
                        imap_accs = await load_email_accounts(session)
                        if acc_id.startswith("browser:") or not imap_accs:
                            prov = acc_id.split(":", 1)[1] if acc_id.startswith("browser:") else ""
                            if not prov:
                                svcs = {
                                    s["id"]: s
                                    for s in browser_service.list_services_status()
                                    if s.get("connected")
                                }
                                if "google" in svcs:
                                    prov = "google"
                                elif "microsoft" in svcs:
                                    prov = "microsoft"
                            if not prov:
                                raise RuntimeError(
                                    "لا يوجد حساب بريد مرتبط (لا OAuth2 ولا IMAP ولا Google/Microsoft في المتصفح الدائم)."
                                )
                            res = await browser_service.send_web_email(
                                provider=prov,
                                to_addr=to_addr,
                                subject=subject,
                                body=body_txt,
                            )
                        else:
                            res = await send_email_via_account(
                                session=session,
                                account_id=acc_id,
                                to_addr=to_addr,
                                subject=subject,
                                body=body_txt,
                            )
                action.status = "EXECUTED"
                action.result_json = json.dumps(res, ensure_ascii=False)
            except Exception as e:  # noqa: BLE001
                action.status = "FAILED"
                action.result_json = json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False)
            action.executed_at = now_iso
            await append_audit_log(
                session=session,
                actor="server",
                event="email_multi_dispatched",
                ref_id=action.id,
                details={"status": action.status},
            )
            return

        # تنفيذ إرسال رسالة واتساب عبر الجسر المباشر (Baileys v7) أو Cloud API الرسمي بعد الموافقة البشرية
        if action.executor == "whatsapp_bridge" or action.kind == "whatsapp_send_message":
            from app.core.channels.whatsapp_bridge import whatsapp_bridge

            try:
                wa_res = await whatsapp_bridge.send_message(
                    session=session,
                    recipient=str(args_data.get("recipient", "")),
                    text_body=str(args_data.get("text") or args_data.get("message") or ""),
                )
                action.status = "EXECUTED"
                wa_res["detail"] = (
                    f"تم إرسال رسالة واتساب بنجاح إلى {wa_res.get('recipient_name') or args_data.get('recipient')}."
                )
                action.result_json = json.dumps(wa_res, ensure_ascii=False)
            except Exception as e:  # noqa: BLE001
                action.status = "FAILED"
                action.result_json = json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False)
            action.executed_at = now_iso
            await append_audit_log(
                session=session,
                actor="server",
                event="whatsapp_direct_dispatched",
                ref_id=action.id,
                details={"status": action.status},
            )
            return

        # تنفيذ إجراءات متصفح سند الدائم (واتساب ويب / تيليجرام ويب / LinkedIn) بعد الموافقة البشرية
        if action.executor == "browser" or action.kind in (
            "browser_send_message",
            "linkedin_apply_assist",
        ):
            from app.core.browser.service import browser_service
            from app.core.channels.whatsapp_bridge import load_whatsapp_config, whatsapp_bridge

            try:
                if action.kind == "browser_send_message":
                    plat = str(args_data.get("platform", "whatsapp_web")).lower().strip()
                    recip = str(args_data.get("recipient", ""))
                    msg_txt = str(args_data.get("text") or args_data.get("message") or "")
                    # إذا كان جسر واتساب المباشر مفعّلاً ومتصلاً، نستخدمه تلقائياً لسرعته وموثوقيته
                    wa_cfg = await load_whatsapp_config(session)
                    wa_live = (
                        await whatsapp_bridge.get_status(auto_start=False)
                        if plat in ("whatsapp", "whatsapp_web")
                        else {}
                    )
                    if plat in ("whatsapp", "whatsapp_web") and (
                        wa_live.get("connected") or wa_cfg.get("mode") == "cloud_api"
                    ):
                        res = await whatsapp_bridge.send_message(
                            session=session, recipient=recip, text_body=msg_txt
                        )
                    else:
                        res = await browser_service.send_web_messenger_reply(
                            platform=plat,
                            recipient=recip,
                            message=msg_txt,
                        )
                else:
                    job_url = str(args_data.get("job_url", ""))
                    nav = await browser_service.navigate(job_url, actor="agent") if job_url else {}
                    res = {
                        "ok": True,
                        "url": nav.get("url", job_url),
                        "detail": "تم فتح الوظيفة وتجهيزها في متصفح سند الدائم؛ يمكنك إكمال أي سؤال نهائي من تبويب المتصفح.",
                    }
                action.status = "EXECUTED"
                action.result_json = json.dumps(res, ensure_ascii=False)
            except Exception as e:  # noqa: BLE001
                action.status = "FAILED"
                action.result_json = json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False)
            action.executed_at = now_iso
            await append_audit_log(
                session=session,
                actor="server",
                event="browser_action_dispatched",
                ref_id=action.id,
                details={"kind": action.kind, "status": action.status},
            )
            return

        # تنفيذ رد Telegram Connected Business Bot الفعلي بعد الموافقة البشرية
        if action.executor == "telegram_business" or action.kind == "telegram_reply":
            from app.core.channels.telegram_business import send_telegram_business_reply

            tg_res = await send_telegram_business_reply(
                session=session,
                business_connection_id=str(args_data.get("business_connection_id", "")),
                chat_id=str(args_data.get("chat_id", "")),
                text=str(args_data.get("text") or args_data.get("draft_text") or ""),
                last_incoming_iso=str(args_data.get("last_incoming_iso", now_iso)),
            )
            action.status = "EXECUTED" if tg_res.get("ok") else "FAILED"
            action.executed_at = now_iso
            action.result_json = json.dumps(tg_res, ensure_ascii=False)
            await append_audit_log(
                session=session,
                actor="server",
                event="telegram_reply_dispatched",
                ref_id=action.id,
                details={"ok": bool(tg_res.get("ok"))},
            )
            return

        # تنفيذ حقيقي لأدوات الخادم بعد الموافقة البشرية
        if action.kind == "remember":
            from app.core.agent.memory import remember

            mem = await remember(
                category=args_data.get("category", "fact"),
                content=args_data.get("content", ""),
                source="user_approved",
                session=session,
            )
            action.status = "EXECUTED"
            action.executed_at = now_iso
            action.result_json = json.dumps({"ok": True, "memory_id": mem.id}, ensure_ascii=False)
            await append_audit_log(
                session=session,
                actor="server",
                event="server_action_executed",
                ref_id=action.id,
                details={"kind": action.kind, "memory_id": mem.id},
            )
            return

        is_test = "PYTEST_CURRENT_TEST" in os.environ or "pytest" in sys.modules
        if is_test and action.kind.startswith("mock_"):
            action.status = "EXECUTED"
            action.executed_at = now_iso
            action.result_json = json.dumps({"ok": True, "detail": "Test mock execution succeeded"})
            await append_audit_log(
                session=session,
                actor="server",
                event="server_action_executed",
                ref_id=action.id,
            )
            return

        # لا نجاح وهمي أبداً في الإنتاج: إذا لم يكن المزود الخارجي مربوطاً نُبلغ بفشل صريح ومفهوم
        action.status = "FAILED"
        action.executed_at = now_iso
        action.result_json = json.dumps(
            {
                "ok": False,
                "error": f"المنفذ الخارجي للأداة '{action.kind}' غير مربوط بعد. اربط الحساب من الإعدادات.",
            },
            ensure_ascii=False,
        )
        await append_audit_log(
            session=session,
            actor="server",
            event="server_action_failed_unconfigured",
            ref_id=action.id,
            details={"kind": action.kind},
        )


hitl_engine = HITLEngine()
