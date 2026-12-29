"""قناة تيليجرام الرسمية عبر Connected Business Bot (Bot API business_connection).

القيود الرسمية الموثقة من core.telegram.org:
- لا يتطلب Telegram Premium لربط بوت الأعمال بالحساب الشخصي.
- يعمل على المحادثات الخاصة (Private Chats) فقط.
- نافذة الرد 24 ساعة من آخر رسالة واردة من الطرف الآخر (لا يبادر بمراسلة باردة).
- كل رد صادر يمر عبر محرك الموافقة البشرية (HITL) ولا يُرسل أبداً دون موافقة.
"""

import contextlib
import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.safety.redactor import classify_and_redact
from app.core.safety.sandbox import SecretVault
from app.core.text.normalize_ar import normalize_ar
from app.db.models import Event, Setting

TELEGRAM_CONFIG_KEY = "channel_telegram_business"
WHATSAPP_WEB_CONFIG_KEY = "channel_whatsapp_web"
REPLY_WINDOW_HOURS = 24


async def get_channels_config(session: AsyncSession) -> dict[str, Any]:
    """جلب حالة القنوات (واتساب/SMS الأساسي، Telegram Business Bot، وWhatsApp Web الاختياري)."""
    tg_res = await session.execute(select(Setting).where(Setting.key == TELEGRAM_CONFIG_KEY))
    tg_row = tg_res.scalar_one_or_none()
    tg_cfg = json.loads(tg_row.value_json) if tg_row else {"enabled": False, "connection_id": None}

    wa_res = await session.execute(select(Setting).where(Setting.key == WHATSAPP_WEB_CONFIG_KEY))
    wa_row = wa_res.scalar_one_or_none()
    wa_cfg = (
        json.loads(wa_row.value_json)
        if wa_row
        else {"enabled": False, "tos_ban_warning_accepted": False}
    )

    return {
        "android_remote_input": {"enabled": True, "primary": True},
        "telegram_business": {
            "enabled": bool(tg_cfg.get("enabled", False)),
            "connection_id": tg_cfg.get("connection_id"),
            "owner_chat_id": tg_cfg.get("owner_chat_id"),
            "notes": "ربط رسمي عبر BotFather Business Mode (محادثات خاصة فقط، نافذة رد 24 ساعة، بدون الحاجة لـ Telegram Premium).",
        },
        "whatsapp_web": {
            "enabled": bool(wa_cfg.get("enabled", False)),
            "tos_ban_warning_accepted": bool(wa_cfg.get("tos_ban_warning_accepted", False)),
            "warning": "تحذير: استخدام WhatsApp Web داخل متصفح آلي يخالف شروط واتساب وقد يعرّض رقمك للحظر. لا يوجد إرسال جماعي، وكل إرسال يتطلب موافقتك.",
        },
    }


def is_within_24h_reply_window(last_incoming_iso: str, now_utc: datetime | None = None) -> bool:
    """التحقق من شرط نافذة الـ 24 ساعة الرسمية لبوتات أعمال تيليجرام."""
    now = now_utc or datetime.now(UTC)
    last_dt = datetime.fromisoformat(last_incoming_iso)
    if last_dt.tzinfo is None:
        last_dt = last_dt.replace(tzinfo=UTC)
    return (now - last_dt) <= timedelta(hours=REPLY_WINDOW_HOURS)


async def handle_telegram_update(session: AsyncSession, update: dict[str, Any]) -> dict[str, Any]:
    """معالجة تحديثات Webhook الرسمية من Telegram Bot API (business_connection & business_message)."""
    now_iso = datetime.now(UTC).isoformat()

    # 1. حفظ/تحديث ربط حساب الأعمال (business_connection)
    if "business_connection" in update:
        bc = update["business_connection"]
        conn_id = str(bc.get("id", ""))
        is_enabled = bool(bc.get("is_enabled", False))
        cfg = {
            "enabled": is_enabled,
            "connection_id": conn_id,
            "can_reply": bool(bc.get("rights", {}).get("can_reply", bc.get("can_reply", False))),
            "updated_at": now_iso,
        }
        res = await session.execute(select(Setting).where(Setting.key == TELEGRAM_CONFIG_KEY))
        row = res.scalar_one_or_none()
        if row:
            row.value_json = json.dumps(cfg, ensure_ascii=False)
            row.updated_at = now_iso
        else:
            session.add(
                Setting(
                    key=TELEGRAM_CONFIG_KEY,
                    value_json=json.dumps(cfg, ensure_ascii=False),
                    updated_at=now_iso,
                )
            )
        await session.commit()
        return {"handled": "business_connection", "enabled": is_enabled}

    # 2. استقبال رسالة واردة في محادثة خاصة مرتبطة (business_message)
    if "business_message" in update:
        msg = update["business_message"]
        chat = msg.get("chat", {})
        if chat.get("type") != "private":
            return {"handled": "ignored_non_private"}

        text_body = msg.get("text") or msg.get("caption") or ""
        if not text_body:
            return {"handled": "ignored_empty"}

        sender_obj = msg.get("from", {})
        sender_name = (
            f"{sender_obj.get('first_name', '')} {sender_obj.get('last_name', '')}".strip()
            or sender_obj.get("username")
            or "Telegram User"
        )
        chat_id = str(chat.get("id", ""))
        msg_id = str(msg.get("message_id", uuid.uuid4().hex[:8]))
        conn_id = str(msg.get("business_connection_id", ""))

        redaction = classify_and_redact(text_body)
        stored_content = None if redaction.classification == "secret" else redaction.redacted_text

        ev = Event(
            id=f"ev_tg_{uuid.uuid4().hex[:14]}",
            source="notification",
            app_package="org.telegram.business_bot",
            external_id=f"tg_biz:{chat_id}:{msg_id}",
            thread_key=f"tg_biz:{conn_id}:{chat_id}",
            sender_name=sender_name,
            content=stored_content,
            content_norm=normalize_ar(stored_content or ""),
            sensitivity=redaction.classification,
            reply_capable=1,
            reply_expires_hint=(
                datetime.now(UTC) + timedelta(hours=REPLY_WINDOW_HOURS)
            ).isoformat(),
            occurred_at=now_iso,
            received_at=now_iso,
        )
        session.add(ev)
        await session.commit()
        return {"handled": "business_message", "event_id": ev.id}

    # 3. معالجة أزرار الموافقة البشرية ثنائية الاتجاه (HITL Inline Callback)
    if "callback_query" in update:
        from app.core.hitl.engine import hitl_engine
        from app.db.models import Action

        cb = update["callback_query"]
        cb_id = str(cb.get("id", ""))
        cb_data = str(cb.get("data") or "")
        if not cb_data.startswith("hitl:"):
            return {"handled": "ignored_callback"}

        parts = cb_data.split(":")
        if len(parts) != 5:
            return {"handled": "invalid_callback_data"}
        _, decision, action_id, version_str, hash_prefix = parts
        decision_upper = decision.upper()
        if decision_upper not in ("APPROVE", "REJECT"):
            return {"handled": "invalid_decision"}

        tg_row = await session.scalar(select(Setting).where(Setting.key == TELEGRAM_CONFIG_KEY))
        tg_cfg = json.loads(tg_row.value_json) if (tg_row and tg_row.value_json) else {}
        owner_chat_id = str(tg_cfg.get("owner_chat_id") or "").strip()

        cb_from_id = str((cb.get("from") or {}).get("id") or "").strip()
        cb_chat_id = str(((cb.get("message") or {}).get("chat") or {}).get("id") or "").strip()
        if not owner_chat_id or (cb_from_id != owner_chat_id and cb_chat_id != owner_chat_id):
            return {"handled": "unauthorized_callback"}

        action = await session.get(Action, action_id)
        if not action:
            return {"handled": "action_not_found"}

        if not action.args_hash.startswith(hash_prefix):
            return {"handled": "hash_mismatch"}

        if action.risk_tier >= 3 and decision_upper == "APPROVE":
            return {"handled": "tier3_requires_biometric_app", "action_id": action.id}

        try:
            updated = await hitl_engine.process_decision(
                session=session,
                device_id=f"telegram:{owner_chat_id}",
                action_id=action.id,
                version=int(version_str),
                args_hash=action.args_hash,
                decision=decision_upper,
                biometric_ok=False,
            )
            await session.commit()
            bot_token = await SecretVault.resolve_for_executor(session, "telegram_bot_token")
            if bot_token and cb_id:
                with contextlib.suppress(Exception):
                    async with httpx.AsyncClient(timeout=6.0) as client:
                        await client.post(
                            f"https://api.telegram.org/bot{bot_token}/answerCallbackQuery",
                            json={
                                "callback_query_id": cb_id,
                                "text": f"الحالة: {updated.status}",
                            },
                        )
            return {
                "handled": "hitl_callback",
                "action_id": updated.id,
                "decision": decision_upper,
                "status": updated.status,
            }
        except ValueError as err:
            return {"handled": "callback_rejected", "error": str(err)}

    return {"handled": "ignored"}


async def send_telegram_hitl_card(
    session: AsyncSession,
    action: Any,
    preview_data: dict[str, Any],
) -> bool:
    """إرسال بطاقة موافقة بشرية (HITL) تفاعلية عبر بوت تيليجرام للمالك الموثوق فقط."""
    tg_row = await session.scalar(select(Setting).where(Setting.key == TELEGRAM_CONFIG_KEY))
    if not tg_row or not tg_row.value_json:
        return False
    tg_cfg = json.loads(tg_row.value_json)
    owner_chat_id = str(tg_cfg.get("owner_chat_id") or "").strip()
    if not tg_cfg.get("enabled") or not owner_chat_id:
        return False

    bot_token = await SecretVault.resolve_for_executor(session, "telegram_bot_token")
    if not bot_token:
        return False

    title = str(preview_data.get("title") or action.kind)
    recipient = (preview_data.get("recipient") or {}).get("name") or ""
    draft = str(preview_data.get("draft_text") or "")[:300]
    tier_label = "مستوى 3 (يتطلب بصمة داخل التطبيق)" if action.risk_tier >= 3 else "مستوى 2 (تأكيد)"
    lines = [f"طلب موافقة — سند\n{title}", f"الخطورة: {tier_label}"]
    if recipient:
        lines.append(f"المستلم: {recipient}")
    if draft:
        lines.append(f"\n{draft}")

    body: dict[str, Any] = {
        "chat_id": owner_chat_id,
        "text": "\n".join(lines),
    }
    if action.risk_tier == 2:
        hash_prefix = str(action.args_hash)[:12]
        body["reply_markup"] = {
            "inline_keyboard": [
                [
                    {
                        "text": "اعتماد وتنفيذ",
                        "callback_data": f"hitl:APPROVE:{action.id}:{action.version}:{hash_prefix}",
                    },
                    {
                        "text": "رفض",
                        "callback_data": f"hitl:REJECT:{action.id}:{action.version}:{hash_prefix}",
                    },
                ]
            ]
        }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"https://api.telegram.org/bot{bot_token}/sendMessage",
                json=body,
            )
            return resp.status_code == 200
    except Exception:  # noqa: BLE001
        return False


async def send_telegram_business_reply(
    session: AsyncSession,
    business_connection_id: str,
    chat_id: str,
    text: str,
    last_incoming_iso: str,
) -> dict[str, Any]:
    """إرسال رد معتمد بشرياً عبر Telegram Business Bot API مع التحقق من نافذة 24 ساعة."""
    if not is_within_24h_reply_window(last_incoming_iso):
        raise ValueError(
            "تجاوزت المحادثة نافذة الـ 24 ساعة الرسمية المسموحة للرد عبر Telegram Business Bot"
        )

    bot_token = await SecretVault.resolve_for_executor(session, "telegram_bot_token")
    if not bot_token:
        raise RuntimeError("رمز بوت تيليجرام غير محفوظ في خزنة الأسرار")

    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.post(
            url,
            json={
                "business_connection_id": business_connection_id,
                "chat_id": chat_id,
                "text": text,
            },
        )
        resp.raise_for_status()
        return dict(resp.json())
