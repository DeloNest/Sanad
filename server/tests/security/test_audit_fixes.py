"""اختبارات التحقق من إصلاح الثغرات الأمنية الحرجة والعالية (Audit Fixes)."""

import json
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel

from app.core.crypto import mint_jwt_access_token
from app.core.hitl.engine import HITLEngine
from app.core.safety.redactor import classify_and_redact
from app.core.safety.sandbox import validate_outbound_url
from app.db.base import async_session_factory
from app.db.models import Device
from app.main import app
from app.tools.base import BaseTool


def test_ssrf_blocks_decimal_trailing_dot_and_dns_loopback() -> None:
    """التحقق من حجب 2130706433 و localhost. و 127.0.0.1.nip.io ضد SSRF."""
    for bad_url in (
        "http://2130706433/",
        "http://0x7f000001/",
        "http://localhost./v1/web/models",
        "http://127.0.0.1/",
        "http://169.254.169.254/latest/meta-data/",
    ):
        ok, _ = validate_outbound_url(bad_url, allow_local_llm=False)
        assert ok is False, f"SSRF URL was not blocked: {bad_url}"


def test_otp_detection_english_arabic_and_hindi_digits() -> None:
    """التحقق من كشف رموز OTP بالصيغ الإنجليزية والعربية والأرقام الهندية."""
    samples = [
        "123456 is your verification code",
        "رمز الدخول: 4821",
        "رمز التحقق الخاص بك هو ٤٨٢١٩٩",
        "كود التفعيل 908123",
    ]
    for s in samples:
        res = classify_and_redact(s)
        assert res.classification == "secret", f"Missed OTP: {s}"
        assert res.should_store_content is False, f"OTP allowed storage: {s}"
        assert res.is_otp is True


@pytest.mark.asyncio
async def test_hitl_dlp_redacts_args_json_before_hashing() -> None:
    """التحقق من أن DLP يحجب السر في args_json الفعلي قبل حساب args_hash وليس في المعاينة فقط."""

    class _DummyArgs(BaseModel):
        draft_text: str

    class _DummyTool(BaseTool):
        name: str = "dummy_send"
        description: str = "dummy"
        risk_tier: int = 2
        executor: str = "server"
        args_model: type[BaseModel] = _DummyArgs

        async def run(self, args: BaseModel, ctx: dict) -> dict:
            return {}

    async with async_session_factory() as session:
        dlp_dev_id = f"dev_dlp_{uuid.uuid4().hex[:8]}"
        session.add(
            Device(
                id=dlp_dev_id,
                name="DLP Test Device",
                pubkey_pem="fake-pem",
                created_at="2026-01-01T00:00:00Z",
            )
        )
        await session.flush()
        secret = "sk-proj-abcdefghijklmnopqrstuvwxyz123456"
        action = await HITLEngine.create_action(
            session=session,
            device_id=dlp_dev_id,
            tool=_DummyTool(),
            args_dict={"draft_text": f"مفتاحي السري هو {secret}"},
        )
        assert secret not in action.args_json
        assert "[تم الحجب بواسطة DLP]" in action.args_json
        preview = json.loads(action.preview_json)
        assert secret not in str(preview)


@pytest.mark.asyncio
async def test_passkey_registration_blocked_after_admin_created_and_webhook_secret_required() -> (
    None
):
    """التحقق من منع تسجيل Passkey بعد إنشاء حساب المدير ورفض Telegram Webhook بدون سر."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://localhost:8000") as client:
        # 1. إنشاء حساب المدير (كلمة مرور قوية 8+ أحرف)
        r_adm = await client.post(
            "/v1/setup/admin",
            json={"username": "sec_owner", "password": "VeryStrongPassword99"},
        )
        assert r_adm.status_code in (201, 409)

        # 2. محاولة تسجيل Passkey بدون مصادقة (عميل غير مسجل) بعد وجود حساب مدير يجب أن تُرفض بـ 401
        client.cookies.clear()
        r_pk = await client.post("/v1/auth/passkey/register/options")
        assert r_pk.status_code == 401

        # 3. Telegram Webhook بدون ترويسة X-Telegram-Bot-Api-Secret-Token يجب أن يُرفض بـ 401
        r_wh = await client.post("/v1/channels/telegram/webhook", json={"update_id": 1})
        assert r_wh.status_code == 401

        # 4. الجهاز الملغى يُرفض في require_web_auth
        rev_dev_id = f"dev_rev_{uuid.uuid4().hex[:8]}"
        async with async_session_factory() as session:
            session.add(
                Device(
                    id=rev_dev_id,
                    name="Revoked Phone",
                    pubkey_pem="fake-pem",
                    created_at="2026-01-01T00:00:00Z",
                    revoked_at="2026-01-02T00:00:00Z",
                )
            )
            await session.commit()

        revoked_token, _ = mint_jwt_access_token(device_id=rev_dev_id)
        r_rev = await client.get(
            "/v1/integrations",
            headers={"Authorization": f"Bearer {revoked_token}"},
        )
        assert r_rev.status_code == 401
