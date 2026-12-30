"""نقاط نهاية معالج الإعداد الأولي (Setup Wizard) وتسجيل الدخول ببيانات المدير ومشاركة نسخة Web Client."""

import hashlib
import hmac
import json
import secrets
import socket
import time
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.security import SESSION_COOKIE_NAME, require_web_auth
from app.core.agent.memory import remember
from app.core.audit import append_audit_log
from app.core.auth.passkey import has_registered_passkeys
from app.core.crypto import mint_jwt_access_token, verify_jwt_access_token
from app.db.base import get_db_session
from app.db.models import Setting

router = APIRouter(tags=["setup"])

ADMIN_ACCOUNT_KEY = "sanad_admin_account"
HOST_CONFIG_KEY = "sanad_host_config"
PBKDF2_ITERATIONS = 600_000
_LOGIN_ATTEMPTS: dict[str, list[float]] = defaultdict(list)
_LOGIN_MAX_ATTEMPTS = 5
_LOGIN_WINDOW_S = 60.0


def _hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${dk.hex()}"


def _verify_password(password: str, stored: str) -> bool:
    try:
        algo, iters_str, salt_hex, hash_hex = stored.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            int(iters_str),
        )
        return hmac.compare_digest(dk.hex(), hash_hex)
    except Exception:
        return False


def _detect_lan_ip() -> str:
    """اكتشاف عنوان IP المحلي للجهاز لتسهيل اقتران تطبيق الهاتف عبر QR."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            ip = str(s.getsockname()[0])
            if ip and not ip.startswith("127."):
                return ip
    except Exception:
        pass
    return "127.0.0.1"


async def _get_setting_dict(session: AsyncSession, key: str) -> dict[str, Any]:
    res = await session.execute(select(Setting).where(Setting.key == key))
    row = res.scalar_one_or_none()
    if not row:
        return {}
    return dict(json.loads(row.value_json))


async def _set_setting_dict(session: AsyncSession, key: str, data: dict[str, Any]) -> None:
    now_iso = datetime.now(UTC).isoformat()
    res = await session.execute(select(Setting).where(Setting.key == key))
    row = res.scalar_one_or_none()
    payload = json.dumps(data, ensure_ascii=False)
    if row:
        row.value_json = payload
        row.updated_at = now_iso
    else:
        session.add(Setting(key=key, value_json=payload, updated_at=now_iso))


class AdminSetupRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=64)
    password: str = Field(..., min_length=8, max_length=128)


class PasswordLoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=128)


class SetupPreferencesRequest(BaseModel):
    language: Literal["ar", "en"] = "ar"
    web_client_sharing: bool = True
    public_url: str = Field(default="", max_length=300)
    assistant_style: str = Field(default="", max_length=500)
    soul_md: str = Field(default="", max_length=12000)


@router.get("/v1/setup/status")
async def get_setup_status(
    request: Request,
    authorization: str | None = Header(default=None),
    sanad_session: str | None = Cookie(default=None),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """حالة معالج الإعداد الأولي والمصادقة وإعدادات مشاركة Web Client."""
    admin = await _get_setting_dict(session, ADMIN_ACCOUNT_KEY)
    cfg = await _get_setting_dict(session, HOST_CONFIG_KEY)
    has_passkeys = await has_registered_passkeys(session)
    has_admin = bool(admin.get("username") and admin.get("password_hash"))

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

    port = request.url.port or (443 if request.url.scheme == "https" else 8000)
    req_host = (request.headers.get("host") or "").strip()
    if req_host and not req_host.startswith(("127.0.0.1", "localhost")):
        scheme = request.headers.get("x-forwarded-proto") or request.url.scheme
        lan_url = f"{scheme}://{req_host}"
    else:
        lan_ip = _detect_lan_ip()
        lan_url = f"http://{lan_ip}:{port}"
    public_url = str(cfg.get("public_url") or "").strip()

    return {
        "completed": bool(cfg.get("setup_completed", False)),
        "has_admin": has_admin,
        "has_passkeys": has_passkeys,
        "authenticated": authenticated,
        "language": cfg.get("language", "ar"),
        "web_client_sharing": bool(cfg.get("web_client_sharing", True)),
        "public_url": public_url,
        "lan_url": public_url or lan_url,
    }


@router.post("/v1/setup/admin", status_code=status.HTTP_201_CREATED)
async def create_admin_account(
    req: AdminSetupRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """إنشاء حساب المدير الأول أثناء معالج الإعداد وفتح جلسة مصادقة."""
    existing = await _get_setting_dict(session, ADMIN_ACCOUNT_KEY)
    if existing.get("username"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="حساب المدير مُعدّ مسبقاً؛ يرجى تسجيل الدخول",
        )

    username = req.username.strip().lower()
    now_iso = datetime.now(UTC).isoformat()
    await _set_setting_dict(
        session,
        ADMIN_ACCOUNT_KEY,
        {
            "username": username,
            "password_hash": _hash_password(req.password),
            "created_at": now_iso,
        },
    )
    await append_audit_log(
        session=session,
        actor=f"admin:{username}",
        event="admin_account_created",
        ref_id=username,
    )
    await session.commit()

    access_token, expires_in = mint_jwt_access_token(
        device_id="web_owner",
        ttl_minutes=60 * 24 * 7,
        extra_claims={"auth": "password", "username": username},
    )
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=access_token,
        httponly=True,
        samesite="lax",
        secure=(request.url.scheme == "https"),
        max_age=expires_in,
    )
    return {"ok": True, "username": username, "access_token": access_token}


@router.post("/v1/auth/login")
async def login_with_password(
    req: PasswordLoginRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """تسجيل الدخول باسم المستخدم وكلمة المرور للمدير مع حماية ضد التخمين (Rate Limiting)."""
    client_ip = request.client.host if request.client else "unknown"
    now_mono = time.monotonic()
    recent = [t for t in _LOGIN_ATTEMPTS[client_ip] if now_mono - t < _LOGIN_WINDOW_S]
    _LOGIN_ATTEMPTS[client_ip] = recent
    if len(recent) >= _LOGIN_MAX_ATTEMPTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="تم تجاوز الحد الأقصى لمحاولات الدخول، يرجى الانتظار دقيقة",
        )

    admin = await _get_setting_dict(session, ADMIN_ACCOUNT_KEY)
    stored_user = str(admin.get("username") or "")
    stored_hash = str(admin.get("password_hash") or "")

    if not stored_user or not stored_hash:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="لم يتم إعداد حساب المدير بعد",
        )

    if req.username.strip().lower() != stored_user or not _verify_password(
        req.password, stored_hash
    ):
        _LOGIN_ATTEMPTS[client_ip].append(now_mono)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="اسم المستخدم أو كلمة المرور غير صحيحة",
        )
    _LOGIN_ATTEMPTS.pop(client_ip, None)

    access_token, expires_in = mint_jwt_access_token(
        device_id="web_owner",
        ttl_minutes=60 * 24 * 7,
        extra_claims={"auth": "password", "username": stored_user},
    )
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=access_token,
        httponly=True,
        samesite="lax",
        secure=(request.url.scheme == "https"),
        max_age=expires_in,
    )
    return {
        "ok": True,
        "username": stored_user,
        "access_token": access_token,
        "expires_in": expires_in,
    }


@router.post("/v1/setup/preferences")
async def save_setup_preferences(
    req: SetupPreferencesRequest,
    actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """حفظ اللغة والتفضيلات وإعداد مشاركة نسخة الـ Web Client عبر المتصفح."""
    cfg = await _get_setting_dict(session, HOST_CONFIG_KEY)
    cfg["language"] = req.language
    cfg["web_client_sharing"] = req.web_client_sharing
    cfg["public_url"] = req.public_url.strip().rstrip("/")
    await _set_setting_dict(session, HOST_CONFIG_KEY, cfg)

    if req.assistant_style.strip():
        await remember(
            category="style",
            content=req.assistant_style.strip(),
            source="setup_wizard",
            session=session,
        )

    if req.soul_md.strip():
        await _set_setting_dict(session, "sanad_soul_md", {"content": req.soul_md.strip()})

    await append_audit_log(
        session=session,
        actor=actor,
        event="host_preferences_updated",
        ref_id=HOST_CONFIG_KEY,
        details={
            "language": req.language,
            "web_client_sharing": req.web_client_sharing,
        },
    )
    await session.commit()
    return {
        "ok": True,
        "language": cfg["language"],
        "web_client_sharing": cfg["web_client_sharing"],
        "public_url": cfg["public_url"],
    }


class AdminProfileUpdateRequest(BaseModel):
    display_name: str = Field(default="", max_length=80)
    username: str | None = Field(default=None, min_length=3, max_length=64)


class AdminPasswordChangeRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


@router.get("/v1/admin/profile")
async def get_admin_profile(
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """جلب بيانات الملف الشخصي للمدير وإعدادات الإدارة العامة."""
    from app.api.health import APP_VERSION

    admin = await _get_setting_dict(session, ADMIN_ACCOUNT_KEY)
    cfg = await _get_setting_dict(session, HOST_CONFIG_KEY)
    return {
        "username": admin.get("username", "admin"),
        "display_name": admin.get("display_name", ""),
        "created_at": admin.get("created_at"),
        "language": cfg.get("language", "ar"),
        "web_client_sharing": bool(cfg.get("web_client_sharing", True)),
        "public_url": cfg.get("public_url", ""),
        "version": APP_VERSION,
        "docker_image": "ghcr.io/delonest/sanad-core:latest",
    }


@router.put("/v1/admin/profile")
async def update_admin_profile(
    req: AdminProfileUpdateRequest,
    actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """تحديث اسم العرض أو اسم المستخدم للمدير."""
    admin = await _get_setting_dict(session, ADMIN_ACCOUNT_KEY)
    if req.display_name is not None:
        admin["display_name"] = req.display_name.strip()
    if req.username and req.username.strip():
        admin["username"] = req.username.strip().lower()
    await _set_setting_dict(session, ADMIN_ACCOUNT_KEY, admin)
    await append_audit_log(
        session=session,
        actor=actor,
        event="admin_profile_updated",
        ref_id=str(admin.get("username", "admin")),
    )
    await session.commit()
    return {
        "ok": True,
        "username": admin.get("username", "admin"),
        "display_name": admin.get("display_name", ""),
    }


@router.post("/v1/admin/password")
async def change_admin_password(
    req: AdminPasswordChangeRequest,
    actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, bool]:
    """تغيير كلمة مرور المدير بعد التحقق من الكلمة الحالية."""
    admin = await _get_setting_dict(session, ADMIN_ACCOUNT_KEY)
    stored_hash = str(admin.get("password_hash") or "")
    if stored_hash and not _verify_password(req.current_password, stored_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="كلمة المرور الحالية غير صحيحة",
        )
    admin["password_hash"] = _hash_password(req.new_password)
    await _set_setting_dict(session, ADMIN_ACCOUNT_KEY, admin)
    await append_audit_log(
        session=session,
        actor=actor,
        event="admin_password_changed",
        ref_id=str(admin.get("username", "admin")),
    )
    await session.commit()
    return {"ok": True}


@router.post("/v1/auth/logout")
async def logout_admin(response: Response) -> dict[str, bool]:
    """تسجيل الخروج وحذف جلسة المتصفح."""
    response.delete_cookie(SESSION_COOKIE_NAME)
    return {"ok": True}


@router.post("/v1/setup/complete")
async def complete_setup(
    actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, bool]:
    """تأكيد إنهاء معالج الإعداد الأولي للـ Host."""
    cfg = await _get_setting_dict(session, HOST_CONFIG_KEY)
    cfg["setup_completed"] = True
    await _set_setting_dict(session, HOST_CONFIG_KEY, cfg)
    await append_audit_log(
        session=session,
        actor=actor,
        event="setup_wizard_completed",
        ref_id=HOST_CONFIG_KEY,
    )
    await session.commit()
    return {"ok": True, "completed": True}
