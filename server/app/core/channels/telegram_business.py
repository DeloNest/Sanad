"""قناة تيليجرام الرسمية عبر Connected Business Bot (Bot API business_connection).

القيود الرسمية الموثقة من core.telegram.org:
- لا يتطلب Telegram Premium لربط بوت الأعمال بالحساب الشخصي.
- يعمل على المحادثات الخاصة (Private Chats) فقط.
- نافذة الرد 24 ساعة من آخر رسالة واردة من الطرف الآخر (لا يبادر بمراسلة باردة).
- كل رد صادر يمر عبر محرك الموافقة البشرية (HITL) ولا يُرسل أبداً دون موافقة.
"""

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

    return {"handled": "ignored"}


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
