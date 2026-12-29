"""نقاط نهاية قنوات المراسلة المباشرة (جسر واتساب المباشر Baileys + Cloud API + Telegram Bot API)."""

import hmac
import json
import secrets
from datetime import UTC, datetime
from typing import Any

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.security import require_web_auth
from app.core.channels.telegram_business import (
    TELEGRAM_CONFIG_KEY,
    WHATSAPP_WEB_CONFIG_KEY,
    get_channels_config,
    handle_telegram_update,
)
from app.core.channels.whatsapp_bridge import (
    load_whatsapp_config,
    save_whatsapp_config,
    whatsapp_bridge,
)
from app.core.safety.sandbox import SecretVault
from app.db.base import get_db_session
from app.db.models import Setting

router = APIRouter(prefix="/v1/channels", tags=["channels"])


class TelegramConfigRequest(BaseModel):
    enabled: bool
    bot_token: str | None = None
    webhook_secret: str | None = None
    owner_chat_id: str | None = None
    dm_policy: str = Field(default="allowlist")
    allowed_users: list[str] = Field(default_factory=list)


class WhatsAppWebConfigRequest(BaseModel):
    enabled: bool
    tos_ban_warning_accepted: bool = False


class WhatsAppDirectConfigRequest(BaseModel):
    enabled: bool = False
    mode: str = Field(default="bridge", description="bridge | cloud_api")
    dm_policy: str = Field(default="allowlist", description="allowlist | open | disabled")
    allowed_users: list[str] = Field(default_factory=list)
    tos_warning_accepted: bool = False
    cloud_access_token: str | None = None
    cloud_phone_number_id: str | None = None
    cloud_graph_version: str = Field(default="v21.0")
    cloud_app_id: str | None = None
    cloud_app_secret: str | None = None


@router.get("/config")
async def get_config(
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    base = await get_channels_config(session)
    wa_cfg = await load_whatsapp_config(session)
    has_cloud_token = bool(
        await SecretVault.resolve_for_executor(session, "whatsapp_cloud_access_token")
    )
    has_tg_token = bool(await SecretVault.resolve_for_executor(session, "telegram_bot_token"))
    wa_live = await whatsapp_bridge.get_status(auto_start=False)
    base["whatsapp_direct"] = {
        **wa_cfg,
        "has_cloud_token": has_cloud_token,
        "live": wa_live,
    }
    base["telegram_business"]["has_bot_token"] = has_tg_token
    return base


# --- WhatsApp Direct Bridge & Official Cloud API ---


@router.get("/whatsapp/status")
async def whatsapp_status(
    auto_start: bool = Query(default=False),
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """جلب الحالة الحيّة لجسر واتساب المباشر مع رمز QR والإعدادات الأمنية."""
    cfg = await load_whatsapp_config(session)
    has_cloud_token = bool(
        await SecretVault.resolve_for_executor(session, "whatsapp_cloud_access_token")
    )
    live = await whatsapp_bridge.get_status(
        auto_start=auto_start or (bool(cfg.get("enabled")) and cfg.get("mode") == "bridge")
    )
    return {
        "ok": True,
        "config": {**cfg, "has_cloud_token": has_cloud_token},
        "live": live,
    }


@router.post("/whatsapp/config")
async def update_whatsapp_direct_config(
    req: WhatsAppDirectConfigRequest,
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """حفظ إعدادات قناة واتساب المباشرة (جسر Baileys أو Cloud API الرسمي) وتطبيق التشغيل/الإيقاف."""
    mode = req.mode.strip().lower()
    if mode not in ("bridge", "cloud_api"):
        raise HTTPException(status_code=400, detail="وضع واتساب يجب أن يكون bridge أو cloud_api")
    dm_policy = req.dm_policy.strip().lower()
    if dm_policy not in ("allowlist", "open", "disabled"):
        raise HTTPException(
            status_code=400, detail="سياسة الرسائل الخاصة يجب أن تكون allowlist أو open أو disabled"
        )

    if req.cloud_access_token and req.cloud_access_token.strip():
        await SecretVault.set_secret(
            session, "whatsapp_cloud_access_token", req.cloud_access_token.strip(), scope="channel"
        )
    if req.cloud_app_secret and req.cloud_app_secret.strip():
        await SecretVault.set_secret(
            session, "whatsapp_cloud_app_secret", req.cloud_app_secret.strip(), scope="channel"
        )

    clean_users = [u.strip() for u in req.allowed_users if u and u.strip()]
    saved = await save_whatsapp_config(
        session,
        {
            "enabled": req.enabled,
            "mode": mode,
            "dm_policy": dm_policy,
            "allowed_users": clean_users,
            "tos_warning_accepted": req.tos_warning_accepted,
            "cloud_phone_number_id": (req.cloud_phone_number_id or "").strip(),
            "cloud_graph_version": (req.cloud_graph_version or "v21.0").strip(),
            "cloud_app_id": (req.cloud_app_id or "").strip(),
        },
    )
    await session.commit()

    if req.enabled and mode == "bridge":
        try:
            live = await whatsapp_bridge.connect()
        except Exception as exc:  # noqa: BLE001
            live = await whatsapp_bridge.get_status(auto_start=False)
            live["last_error"] = str(exc)
    elif not req.enabled:
        live = await whatsapp_bridge.disconnect()
    else:
        live = await whatsapp_bridge.get_status(auto_start=False)

    return {"ok": True, "config": saved, "live": live}


@router.post("/whatsapp/connect")
async def connect_whatsapp_bridge(
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """تشغيل جسر واتساب المباشر فوراً وتوليد رمز QR للربط."""
    cfg = await load_whatsapp_config(session)
    if not cfg.get("enabled"):
        await save_whatsapp_config(session, {**cfg, "enabled": True, "mode": "bridge"})
        await session.commit()
    try:
        live = await whatsapp_bridge.connect()
        return {"ok": True, "live": live}
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/whatsapp/disconnect")
async def disconnect_whatsapp_bridge(
    _actor: str = Depends(require_web_auth),
) -> dict[str, Any]:
    live = await whatsapp_bridge.disconnect()
    return {"ok": True, "live": live}


@router.post("/whatsapp/logout")
async def logout_whatsapp_bridge(
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """فصل رقم واتساب ومسح بيانات الجلسة المحفوظة لإعادة المسح من جديد."""
    live = await whatsapp_bridge.logout()
    cfg = await load_whatsapp_config(session)
    await save_whatsapp_config(session, {**cfg, "enabled": False})
    await session.commit()
    return {"ok": True, "live": live}


@router.get("/whatsapp/chats")
async def list_whatsapp_chats(
    query: str = Query(default=""),
    limit: int = Query(default=25, ge=1, le=100),
    _actor: str = Depends(require_web_auth),
) -> dict[str, Any]:
    try:
        return await whatsapp_bridge.list_chats(query=query, limit=limit)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/whatsapp/messages")
async def list_whatsapp_messages(
    recipient: str = Query(default=""),
    limit: int = Query(default=20, ge=1, le=60),
    _actor: str = Depends(require_web_auth),
) -> dict[str, Any]:
    try:
        return await whatsapp_bridge.get_messages(recipient=recipient, limit=limit)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/whatsapp/webhook-bridge")
async def whatsapp_bridge_incoming_webhook(
    payload: dict[str, Any],
    x_bridge_secret: str | None = Header(default=None),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """استقبال رسائل واتساب الحية من الجسر المحلي (127.0.0.1 فقط وبمفتاح X-Bridge-Secret)."""
    if not x_bridge_secret or not hmac.compare_digest(
        x_bridge_secret.strip(), whatsapp_bridge.bridge_secret
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid bridge secret"
        )
    return await whatsapp_bridge.ingest_incoming_message(session, payload)


# --- Telegram Official Bot API & Connected Business Bot ---


@router.post("/telegram/config")
async def update_telegram_config(
    req: TelegramConfigRequest,
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    now_iso = datetime.now(UTC).isoformat()
    if req.bot_token and req.bot_token.strip():
        await SecretVault.set_secret(
            session, "telegram_bot_token", req.bot_token.strip(), scope="channel"
        )
    webhook_secret = (req.webhook_secret or "").strip() or secrets.token_urlsafe(24)
    await SecretVault.set_secret(
        session, "telegram_webhook_secret", webhook_secret, scope="channel"
    )

    res = await session.execute(select(Setting).where(Setting.key == TELEGRAM_CONFIG_KEY))
    row = res.scalar_one_or_none()
    existing = json.loads(row.value_json) if row else {}
    existing["enabled"] = req.enabled
    existing["dm_policy"] = req.dm_policy
    if req.owner_chat_id is not None:
        existing["owner_chat_id"] = req.owner_chat_id.strip()
    existing["allowed_users"] = [u.strip() for u in req.allowed_users if u and u.strip()]
    existing["updated_at"] = now_iso
    if row:
        row.value_json = json.dumps(existing, ensure_ascii=False)
        row.updated_at = now_iso
    else:
        session.add(
            Setting(
                key=TELEGRAM_CONFIG_KEY,
                value_json=json.dumps(existing, ensure_ascii=False),
                updated_at=now_iso,
            )
        )
    await session.commit()
    return {"ok": True, "enabled": req.enabled}


@router.post("/telegram/test")
async def test_telegram_bot(
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """فحص صلاحية رمز بوت تيليجرام مباشرة عبر Telegram Bot API الرسمي (getMe)."""
    bot_token = await SecretVault.resolve_for_executor(session, "telegram_bot_token")
    if not bot_token:
        raise HTTPException(status_code=400, detail="أدخل رمز البوت (Bot Token) واحفظه أولاً.")
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            r = await client.get(f"https://api.telegram.org/bot{bot_token}/getMe")
            data = r.json()
            if not data.get("ok"):
                return {
                    "ok": False,
                    "error": data.get("description") or "رمز البوت غير صالح",
                }
            bot = data.get("result") or {}
            return {
                "ok": True,
                "username": bot.get("username"),
                "first_name": bot.get("first_name"),
                "can_connect_to_business": bool(bot.get("can_connect_to_business", False)),
            }
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}


@router.post("/telegram/webhook")
async def telegram_webhook(
    update: dict[str, Any],
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """استقبال تحديثات Telegram Webhook بعد التحقق الإلزامي من ترويسة Secret Token."""
    expected_secret = await SecretVault.resolve_for_executor(session, "telegram_webhook_secret")
    if not expected_secret or not x_telegram_bot_api_secret_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="مفتاح التحقق من Telegram Webhook غير مضبوط أو مفقود",
        )
    if not hmac.compare_digest(x_telegram_bot_api_secret_token.strip(), expected_secret):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="رمز التحقق من Telegram Webhook غير صالح",
        )
    return await handle_telegram_update(session, update)


@router.post("/whatsapp-web/config")
async def update_whatsapp_web_config(
    req: WhatsAppWebConfigRequest,
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """تفعيل/تعطيل WhatsApp Web الاختياري — يتطلب إقراراً صريحاً بتحذير الحظر قبل التفعيل."""
    if req.enabled and not req.tos_ban_warning_accepted:
        raise HTTPException(
            status_code=400,
            detail="يجب الإقرار بتحذير مخالفة شروط واتساب واحتمال حظر الرقم قبل تفعيل WhatsApp Web.",
        )

    now_iso = datetime.now(UTC).isoformat()
    cfg = {
        "enabled": req.enabled,
        "tos_ban_warning_accepted": req.tos_ban_warning_accepted,
        "bulk_send_forbidden": True,
        "hitl_required": True,
        "updated_at": now_iso,
    }
    res = await session.execute(select(Setting).where(Setting.key == WHATSAPP_WEB_CONFIG_KEY))
    row = res.scalar_one_or_none()
    if row:
        row.value_json = json.dumps(cfg, ensure_ascii=False)
        row.updated_at = now_iso
    else:
        session.add(
            Setting(
                key=WHATSAPP_WEB_CONFIG_KEY,
                value_json=json.dumps(cfg, ensure_ascii=False),
                updated_at=now_iso,
            )
        )
    await session.commit()
    return {"ok": True, **cfg}
