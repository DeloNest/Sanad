"""نقطة ربط الرسائل الواردة من WebSocket مع الطابور الدائم وحلقة الوكيل ومحرك HITL بدون حجب."""

import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select

from app.core.audit import append_audit_log
from app.core.hitl.engine import hitl_engine
from app.core.queue.manager import task_queue
from app.core.safety.logging_filter import logger
from app.core.safety.sanitize import wrap_untrusted
from app.core.ws.connection_manager import connection_manager
from app.core.ws.protocol import make_envelope
from app.db.base import async_session_factory
from app.db.models import Action


async def route_incoming_ws_message(
    device_id: str,
    msg_type: str,
    payload: dict[str, Any],
) -> None:
    """توجيه الرسائل الواردة من الجهاز فوراً بدون حجب حلقة WebSocket."""
    if msg_type == "user_message":
        await _handle_user_message(device_id, payload)
    elif msg_type == "action_decision":
        await _handle_action_decision(device_id, payload)
    elif msg_type == "device_exec_result":
        await _handle_device_exec_result(device_id, payload)
    elif msg_type == "cancel":
        await _handle_cancel(device_id, payload)
    else:
        logger.warning("unhandled_ws_app_message", device_id=device_id, msg_type=msg_type)


async def _handle_user_message(device_id: str, payload: dict[str, Any]) -> None:
    """استلام رسالة المستخدم وتأكيد الاستلام (< 50ms) وإدراجها في الطابور الدائم."""
    text = payload.get("text", "").strip()
    attachments = payload.get("attachments", [])
    client_msg_id = payload.get("client_msg_id") or payload.get("idempotency_key")

    if not text and not attachments:
        await connection_manager.send_json(
            device_id,
            make_envelope(
                "error", {"code": "EMPTY_MESSAGE", "message": "لا يمكن إرسال رسالة فارغة"}
            ),
        )
        return

    full_message = text
    has_attachments = bool(attachments)
    if attachments:
        attach_notes = []
        for att in attachments:
            fname = att.get("filename", "ملف")
            fid = att.get("file_id", "")
            ftext = att.get("extracted_text", "")
            if ftext:
                safe_block = wrap_untrusted(ftext, source="attachment", ref=fid)
                attach_notes.append(f"[مستند مرفق: {fname} (ID: {fid})]\n{safe_block}")
            else:
                attach_notes.append(f"[مستند مرفق: {fname} (ID: {fid})]")
        if attach_notes:
            prefix = "\n\n".join(attach_notes)
            full_message = f"{prefix}\n\nطلب المستخدم: {text}" if text else prefix

    conversation_id = str(payload.get("conversation_id") or "").strip() or None
    if not conversation_id:
        import uuid as _uuid

        conversation_id = f"conv_{_uuid.uuid4().hex[:16]}"

    idem_key = f"chat:{device_id}:{client_msg_id}" if client_msg_id else None
    task_row, is_new = await task_queue.enqueue(
        device_id=device_id,
        kind="chat_turn",
        payload={
            "user_message": full_message,
            "has_attachments": has_attachments,
            "conversation_id": conversation_id,
        },
        idempotency_key=idem_key,
    )

    # تأكيد استلام فوري (< 300ms) حتى قبل استدعاء النموذج
    await connection_manager.send_json(
        device_id,
        make_envelope(
            "message_ack",
            {
                "task_id": task_row.id,
                "status": task_row.status,
                "deduplicated": not is_new,
                "conversation_id": conversation_id,
                "client_msg_id": client_msg_id,
            },
        ),
    )


async def _handle_action_decision(device_id: str, payload: dict[str, Any]) -> None:
    """معالجة قرار المستخدم حول إجراء معلّق (APPROVE أو REJECT أو EDIT)."""
    action_id = payload.get("action_id")
    version = payload.get("version", 1)
    args_hash = payload.get("args_hash", "")
    decision = payload.get("decision", "REJECT")
    edited_text = payload.get("edited_text")
    biometric_ok = payload.get("biometric_ok", False)

    if not action_id or not args_hash:
        await connection_manager.send_json(
            device_id,
            make_envelope(
                "error",
                {"code": "INVALID_DECISION_PAYLOAD", "message": "Missing action_id or args_hash"},
            ),
        )
        return

    async with async_session_factory() as session:
        try:
            target_action = await hitl_engine.process_decision(
                session=session,
                device_id=device_id,
                action_id=action_id,
                version=version,
                args_hash=args_hash,
                decision=decision,
                edited_text=edited_text,
                biometric_ok=biometric_ok,
            )

            detail_msg: str | None = None
            if target_action.result_json:
                try:
                    res_data = json.loads(target_action.result_json)
                    if isinstance(res_data, dict):
                        detail_msg = (
                            res_data.get("error")
                            or res_data.get("detail")
                            or res_data.get("message")
                        )
                except Exception:  # noqa: BLE001
                    detail_msg = None

            await connection_manager.enqueue_and_send(
                session=session,
                device_id=device_id,
                msg_type="action_update",
                payload={
                    "action_id": target_action.id,
                    "version": target_action.version,
                    "status": target_action.status,
                    "detail": detail_msg,
                },
            )

            # إشعار نصي واضح داخل نفس المحادثة بعد تنفيذ إجراءات الخادم/المتصفح/البريد/واتساب (لا فشل صامت)
            if (
                target_action.executor
                in ("server", "whatsapp_bridge", "browser", "email_multi", "telegram_business")
                or target_action.kind
                in (
                    "whatsapp_send_message",
                    "browser_send_message",
                    "linkedin_apply_assist",
                    "email_send",
                    "telegram_reply",
                )
            ) and (target_action.status in ("EXECUTED", "FAILED")):
                conv_id: str | None = None
                if target_action.preview_json:
                    try:
                        prev = json.loads(target_action.preview_json)
                        conv_id = prev.get("conversation_id")
                    except Exception:  # noqa: BLE001
                        conv_id = None
                if target_action.status == "EXECUTED":
                    summary = detail_msg or "تم تنفيذ الإجراء بنجاح."
                else:
                    summary = (
                        f"تعذر تنفيذ الإجراء: {detail_msg or 'حدث خطأ غير متوقع أثناء التنفيذ.'}"
                    )
                await connection_manager.enqueue_and_send(
                    session=session,
                    device_id=device_id,
                    msg_type="assistant_message",
                    payload={
                        "conversation_id": conv_id,
                        "text": summary,
                        "tts_ok": True,
                    },
                )
        except Exception as e:
            logger.warning("decision_processing_failed", action_id=action_id, error=str(e))
            await connection_manager.send_json(
                device_id,
                make_envelope(
                    "error",
                    {"code": "DECISION_FAILED", "message": str(e), "action_id": action_id},
                ),
            )


async def _handle_device_exec_result(device_id: str, payload: dict[str, Any]) -> None:
    """معالجة نتيجة تنفيذ الإجراء على الجهاز الجوال وتحديث الحالة وسجل التدقيق."""
    action_id = payload.get("action_id")
    status = payload.get("status", "FAILED")
    detail = payload.get("detail")
    fallback_used = payload.get("fallback_used", False)

    if not action_id:
        return

    now_iso = datetime.now(UTC).isoformat()
    async with async_session_factory() as session:
        stmt = select(Action).where(Action.id == action_id)
        res = await session.execute(stmt)
        action = res.scalar_one_or_none()
        if not action:
            logger.warning("exec_result_unknown_action", action_id=action_id)
            return

        if str(status).upper() in ("SENT_VERIFIED", "SENT_UNVERIFIED", "SUCCESS"):
            action.status = "EXECUTED"
        else:
            action.status = "FAILED"

        action.executed_at = now_iso
        action.result_json = json.dumps(
            {"status": status, "fallback_used": fallback_used, "detail": detail},
            ensure_ascii=False,
        )

        await append_audit_log(
            session=session,
            actor=f"device:{device_id}",
            event="device_exec_result_received",
            ref_id=action.id,
            details={"status": status, "fallback_used": fallback_used},
        )

        await connection_manager.enqueue_and_send(
            session=session,
            device_id=device_id,
            msg_type="action_update",
            payload={
                "action_id": action.id,
                "version": action.version,
                "status": action.status,
                "detail": detail,
            },
        )


async def _handle_cancel(device_id: str, payload: dict[str, Any]) -> None:
    """إلغاء مهمة وكيل جارية أو إجراء معلّق فوراً بزر واحد."""
    task_id = payload.get("task_id")
    if task_id:
        await task_queue.cancel(task_id, device_id=device_id)
        return

    action_id = payload.get("action_id")
    if not action_id:
        # إذا لم يُحدد معرف، نلغي جميع المهام الجارية للجهاز
        await task_queue.cancel_all_for_device(device_id)
        return

    now_iso = datetime.now(UTC).isoformat()
    async with async_session_factory() as session:
        stmt = select(Action).where(Action.id == action_id)
        res = await session.execute(stmt)
        action = res.scalar_one_or_none()
        if action and action.status == "PENDING_APPROVAL":
            action.status = "CANCELLED"
            action.decided_at = now_iso
            action.decided_by_device = device_id
            await append_audit_log(
                session=session,
                actor=f"user:{device_id}",
                event="action_cancelled_by_user",
                ref_id=action.id,
            )
            await connection_manager.enqueue_and_send(
                session=session,
                device_id=device_id,
                msg_type="action_update",
                payload={"action_id": action.id, "version": action.version, "status": "CANCELLED"},
            )
