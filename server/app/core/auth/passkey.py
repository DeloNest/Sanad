"""محرك المصادقة عبر مفاتيح المرور Passkeys (WebAuthn / FIDO2) باستخدام مكتبة webauthn الرسمية."""

import base64
import json
import secrets
import time
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers.structs import (
    AttestationConveyancePreference,
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from app.config import settings
from app.core.audit import append_audit_log
from app.db.models import WebAuthnCredential

# مخزن تحديات WebAuthn مؤقت في الذاكرة (صالح لمدة 5 دقائق فقط، يُستخدم مرة واحدة)
_CHALLENGE_STORE: dict[str, tuple[bytes, float]] = {}
_CHALLENGE_TTL_S = 300.0


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def _prune_challenges() -> None:
    now = time.time()
    expired = [k for k, (_, exp) in _CHALLENGE_STORE.items() if exp < now]
    for k in expired:
        _CHALLENGE_STORE.pop(k, None)


def _store_challenge(challenge: bytes) -> str:
    _prune_challenges()
    cid = secrets.token_urlsafe(16)
    _CHALLENGE_STORE[cid] = (challenge, time.time() + _CHALLENGE_TTL_S)
    return cid


def _consume_challenge(challenge_id: str) -> bytes:
    _prune_challenges()
    entry = _CHALLENGE_STORE.pop(challenge_id, None)
    if entry is None:
        raise ValueError("تحدي Passkey غير موجود أو منتهي الصلاحية")
    challenge, exp = entry
    if exp < time.time():
        raise ValueError("انتهت صلاحية تحدي Passkey")
    return challenge


async def has_registered_passkeys(session: AsyncSession) -> bool:
    count = await session.scalar(select(func.count(WebAuthnCredential.credential_id))) or 0
    return count > 0


async def begin_registration(
    session: AsyncSession,
    label: str = "جهازي الرئيسي",
    rp_id: str | None = None,
) -> dict[str, Any]:
    """توليد خيارات تسجيل Passkey جديدة."""
    res = await session.execute(select(WebAuthnCredential.credential_id))
    existing_ids = [
        PublicKeyCredentialDescriptor(id=_b64url_decode(cid)) for cid in res.scalars().all()
    ]

    options = generate_registration_options(
        rp_id=rp_id or settings.webauthn_rp_id,
        rp_name=settings.webauthn_rp_name,
        user_id=b"sanad-owner",
        user_name="owner@sanad.local",
        user_display_name=label,
        attestation=AttestationConveyancePreference.NONE,
        exclude_credentials=existing_ids,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.PREFERRED,
            user_verification=UserVerificationRequirement.PREFERRED,
        ),
    )
    challenge_id = _store_challenge(options.challenge)
    return {
        "challenge_id": challenge_id,
        "options": json.loads(options_to_json(options)),
    }


async def complete_registration(
    session: AsyncSession,
    challenge_id: str,
    credential: dict[str, Any],
    label: str = "جهازي الرئيسي",
    rp_id: str | None = None,
    origin: str | None = None,
) -> WebAuthnCredential:
    """التحقق من استجابة تسجيل Passkey وحفظ المفتاح العام في قاعدة البيانات."""
    expected_challenge = _consume_challenge(challenge_id)
    verification = verify_registration_response(
        credential=credential,
        expected_challenge=expected_challenge,
        expected_rp_id=rp_id or settings.webauthn_rp_id,
        expected_origin=origin or settings.webauthn_origin,
        require_user_verification=False,
    )

    cred_id_b64 = _b64url_encode(verification.credential_id)
    now_iso = datetime.now(UTC).isoformat()
    row = WebAuthnCredential(
        credential_id=cred_id_b64,
        public_key=verification.credential_public_key,
        sign_count=verification.sign_count,
        label=label,
        transports_json="[]",
        created_at=now_iso,
        last_used_at=now_iso,
    )
    session.add(row)
    await append_audit_log(
        session=session,
        actor="web_owner",
        event="passkey_registered",
        ref_id=cred_id_b64[:16],
        details={"label": label},
    )
    await session.commit()
    return row


async def begin_authentication(
    session: AsyncSession,
    rp_id: str | None = None,
) -> dict[str, Any]:
    """توليد خيارات تسجيل الدخول عبر Passkey."""
    res = await session.execute(select(WebAuthnCredential.credential_id))
    allow_creds = [
        PublicKeyCredentialDescriptor(id=_b64url_decode(cid)) for cid in res.scalars().all()
    ]
    if not allow_creds:
        raise ValueError("لا يوجد Passkey مسجل بعد")

    options = generate_authentication_options(
        rp_id=rp_id or settings.webauthn_rp_id,
        allow_credentials=allow_creds,
        user_verification=UserVerificationRequirement.PREFERRED,
    )
    challenge_id = _store_challenge(options.challenge)
    return {
        "challenge_id": challenge_id,
        "options": json.loads(options_to_json(options)),
    }


async def complete_authentication(
    session: AsyncSession,
    challenge_id: str,
    credential: dict[str, Any],
    rp_id: str | None = None,
    origin: str | None = None,
) -> WebAuthnCredential:
    """التحقق من توقيع Passkey وتحديث عداد التوقيع (Sign Count)."""
    expected_challenge = _consume_challenge(challenge_id)
    raw_id = credential.get("id") or credential.get("rawId") or ""
    if not raw_id:
        raise ValueError("معرّف مفتاح المرور مفقود")

    res = await session.execute(
        select(WebAuthnCredential).where(WebAuthnCredential.credential_id == raw_id)
    )
    stored = res.scalar_one_or_none()
    if not stored:
        raise ValueError("مفتاح المرور غير مسجل في هذا الخادم")

    verification = verify_authentication_response(
        credential=credential,
        expected_challenge=expected_challenge,
        expected_rp_id=rp_id or settings.webauthn_rp_id,
        expected_origin=origin or settings.webauthn_origin,
        credential_public_key=stored.public_key,
        credential_current_sign_count=stored.sign_count,
        require_user_verification=False,
    )

    stored.sign_count = verification.new_sign_count
    stored.last_used_at = datetime.now(UTC).isoformat()
    await append_audit_log(
        session=session,
        actor="web_owner",
        event="passkey_login_success",
        ref_id=stored.credential_id[:16],
    )
    await session.commit()
    return stored
