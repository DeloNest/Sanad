"""نقاط نهاية قنوات المراسلة (Telegram Connected Business Bot وWhatsApp Web الاختياري)."""

import hmac
import json
import secrets
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.security import require_web_auth
from app.core.channels.telegram_business import (
    TELEGRAM_CONFIG_KEY,
    WHATSAPP_WEB_CONFIG_KEY,
    get_channels_config,
    handle_telegram_update,
)
from app.core.safety.sandbox import SecretVault
from app.db.base import get_db_session
from app.db.models import Setting

router = APIRouter(prefix="/v1/channels", tags=["channels"])


class TelegramConfigRequest(BaseModel):
    enabled: bool
    bot_token: str | None = None
    webhook_secret: str | None = None


class WhatsAppWebConfigRequest(BaseModel):
    enabled: bool
    tos_ban_warning_accepted: bool = False


@router.get("/config")
async def get_config(
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    return await get_channels_config(session)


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
