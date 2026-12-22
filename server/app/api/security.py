"""نقاط نهاية الأمان: Passkeys (WebAuthn)، زر الإيقاف الطارئ (R-17)، وإلغاء الأجهزة."""

import contextlib
import json
import os
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import append_audit_log
from app.core.auth.passkey import (
    begin_authentication,
    begin_registration,
    complete_authentication,
    complete_registration,
    has_registered_passkeys,
)
from app.core.crypto import mint_jwt_access_token, verify_jwt_access_token
from app.core.safety.kill_switch import is_kill_switch_active, set_kill_switch
from app.core.ws.connection_manager import connection_manager
from app.db.base import get_db_session
from app.db.models import Device, Setting

router = APIRouter(tags=["security"])

SESSION_COOKIE_NAME = "sanad_session"
ADMIN_ACCOUNT_KEY = "sanad_admin_account"


async def _has_admin_account(session: AsyncSession) -> bool:
    res = await session.execute(select(Setting).where(Setting.key == ADMIN_ACCOUNT_KEY))
    row = res.scalar_one_or_none()
    if not row:
        return False
    data = json.loads(row.value_json)
    return bool(data.get("username") and data.get("password_hash"))


async def require_web_auth(
    authorization: str | None = Header(default=None),
    sanad_session: str | None = Cookie(default=None),
    session: AsyncSession = Depends(get_db_session),
) -> str:
    """التحقق الإلزامي من هوية المالك عبر الجلسة أو Bearer JWT مع رفض أي جهاز ملغى."""
    token = ""
    if authorization and authorization.startswith("Bearer "):
        token = authorization[7:].strip()
    elif sanad_session:
        token = sanad_session.strip()

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="المصادقة مطلوبة (تسجيل الدخول أو Passkey أو Bearer Token)",
        )
    try:
        claims = verify_jwt_access_token(token)
        actor = str(claims.get("device_id") or claims.get("sub") or "")
        if not actor:
            raise ValueError("missing actor")
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="جلسة غير صالحة أو منتهية الصلاحية",
        ) from e

    # إذا كان الرمز تابعاً لجهاز مقترن وليس web_owner، نتحقق أنه غير ملغى في قاعدة البيانات
    if actor != "web_owner":
        res = await session.execute(select(Device).where(Device.id == actor))
        dev = res.scalar_one_or_none()
        if not dev or dev.revoked_at is not None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="تم إلغاء صلاحية هذا الجهاز",
            )
    return actor


def _resolve_rp_and_origin(request: Request) -> tuple[str, str]:
    configured_rp = os.environ.get("WEBAUTHN_RP_ID", "").strip()
    configured_origin = os.environ.get("WEBAUTHN_ORIGIN", "").strip().rstrip("/")
    req_origin = (
        request.headers.get("origin") or f"{request.url.scheme}://{request.url.netloc}"
    ).rstrip("/")
    if configured_origin and req_origin != configured_origin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Origin غير مطابق لإعداد WEBAUTHN_ORIGIN المعتمد",
        )
    origin = configured_origin or req_origin
    rp_id = configured_rp or (request.url.hostname or "localhost")
    return rp_id, origin


class PasskeyRegisterVerifyRequest(BaseModel):
    challenge_id: str
    credential: dict[str, Any]
    label: str = Field(default="جهازي الرئيسي", max_length=64)


class PasskeyLoginVerifyRequest(BaseModel):
    challenge_id: str
    credential: dict[str, Any]


class KillSwitchRequest(BaseModel):
    active: bool
    reason: str = Field(default="", max_length=200)


@router.get("/v1/auth/passkey/status")
async def passkey_status(
    authorization: str | None = Header(default=None),
    sanad_session: str | None = Cookie(default=None),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, bool]:
    """معرفة هل توجد مفاتيح مرور مسجلة وهل الجلسة الحالية مصادق عليها."""
    registered = await has_registered_passkeys(session)
    authenticated = False
    token = ""
    if authorization and authorization.startswith("Bearer "):
        token = authorization[7:].strip()
    elif sanad_session:
        token = sanad_session.strip()
    if token:
        try:
            verify_jwt_access_token(token)
            authenticated = True
        except ValueError:
            authenticated = False
    return {"has_passkeys": registered, "authenticated": authenticated}


@router.post("/v1/auth/passkey/register/options")
async def passkey_register_options(
    request: Request,
    authorization: str | None = Header(default=None),
    sanad_session: str | None = Cookie(default=None),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """بدء تسجيل Passkey جديد (مفتوح فقط قبل إنشاء حساب المدير أو أول Passkey)."""
    if await _has_admin_account(session) or await has_registered_passkeys(session):
        await require_web_auth(
            authorization=authorization, sanad_session=sanad_session, session=session
        )
    rp_id, _ = _resolve_rp_and_origin(request)
    return await begin_registration(session=session, rp_id=rp_id)


@router.post("/v1/auth/passkey/register/verify", status_code=status.HTTP_201_CREATED)
async def passkey_register_verify(
    req: PasskeyRegisterVerifyRequest,
    request: Request,
    response: Response,
    authorization: str | None = Header(default=None),
    sanad_session: str | None = Cookie(default=None),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """إتمام تسجيل Passkey وإصدار جلسة مصادقة آمنة."""
    if await _has_admin_account(session) or await has_registered_passkeys(session):
        await require_web_auth(
            authorization=authorization, sanad_session=sanad_session, session=session
        )
    rp_id, origin = _resolve_rp_and_origin(request)
    try:
        cred = await complete_registration(
            session=session,
            challenge_id=req.challenge_id,
            credential=req.credential,
            label=req.label,
            rp_id=rp_id,
            origin=origin,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"فشل التحقق من Passkey: {e}") from e

    access_token, expires_in = mint_jwt_access_token(
        device_id="web_owner",
        ttl_minutes=60 * 12,
        extra_claims={"auth": "passkey", "cred_id": cred.credential_id[:16]},
    )
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=access_token,
        httponly=True,
        samesite="lax",
        secure=(request.url.scheme == "https"),
        max_age=expires_in,
    )
    return {"ok": True, "credential_id": cred.credential_id, "label": cred.label}


@router.post("/v1/auth/passkey/login/options")
async def passkey_login_options(
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """بدء تسجيل الدخول عبر Passkey."""
    rp_id, _ = _resolve_rp_and_origin(request)
    try:
        return await begin_authentication(session=session, rp_id=rp_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.post("/v1/auth/passkey/login/verify")
async def passkey_login_verify(
    req: PasskeyLoginVerifyRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """التحقق من توقيع Passkey وفتح جلسة ويب مصادقة."""
    rp_id, origin = _resolve_rp_and_origin(request)
    try:
        cred = await complete_authentication(
            session=session,
            challenge_id=req.challenge_id,
            credential=req.credential,
            rp_id=rp_id,
            origin=origin,
        )
    except Exception as e:
        raise HTTPException(status_code=401, detail=f"فشل تسجيل الدخول بـ Passkey: {e}") from e

    access_token, expires_in = mint_jwt_access_token(
        device_id="web_owner",
        ttl_minutes=60 * 12,
        extra_claims={"auth": "passkey", "cred_id": cred.credential_id[:16]},
    )
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=access_token,
        httponly=True,
        samesite="lax",
        secure=(request.url.scheme == "https"),
        max_age=expires_in,
    )
    return {"ok": True, "access_token": access_token, "expires_in": expires_in}


@router.post("/v1/auth/passkey/logout")
async def passkey_logout(response: Response) -> dict[str, bool]:
    response.delete_cookie(SESSION_COOKIE_NAME)
    return {"ok": True}


@router.get("/v1/security/kill-switch")
async def get_kill_switch_status(
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, bool]:
    """قراءة حالة زر الإيقاف الطارئ (R-17)."""
    return {"active": await is_kill_switch_active(session)}


@router.post("/v1/security/kill-switch")
async def toggle_kill_switch(
    req: KillSwitchRequest,
    actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, object]:
    """تفعيل أو تعطيل زر الإيقاف الطارئ فوراً (R-17)."""
    return await set_kill_switch(
        session=session,
        active=req.active,
        actor=actor,
        reason=req.reason,
    )


@router.post("/v1/security/devices/{device_id}/revoke")
async def revoke_device(
    device_id: str,
    actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """إلغاء صلاحية أي جهاز مقترن فوراً وفصل اتصاله الحي."""
    res = await session.execute(select(Device).where(Device.id == device_id))
    device = res.scalar_one_or_none()
    if not device:
        raise HTTPException(status_code=404, detail="الجهاز غير موجود")

    now_iso = datetime.now(UTC).isoformat()
    device.revoked_at = now_iso
    await append_audit_log(
        session=session,
        actor=actor,
        event="device_revoked_by_owner",
        ref_id=device.id,
        details={"device_name": device.name},
    )
    await session.commit()

    # قطع اتصال WebSocket الحي للجهاز فوراً إن كان متصلاً
    ws = connection_manager.active_connections.get(device_id)
    if ws:
        with contextlib.suppress(Exception):
            await ws.close(code=4001, reason="Device revoked")
        connection_manager.disconnect(device_id, ws)

    return {"ok": True, "device_id": device_id, "revoked_at": now_iso}
