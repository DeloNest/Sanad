"""اختبارات وحدة وتكامل حقيقية لجسر واتساب المباشر (Baileys v7) وقنوات المراسلة."""

from __future__ import annotations

import asyncio
import os
import socket
import subprocess
from pathlib import Path

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.api.security import require_web_auth
from app.core.agent.router import route_request
from app.core.channels.whatsapp_bridge import (
    is_sender_allowed,
    normalize_phone_digits,
    whatsapp_bridge,
)
from app.core.safety.sandbox import SecretVault
from app.db.base import async_session_factory
from app.db.models import Event
from app.main import app
from app.tools.registry import tool_registry


def test_whatsapp_direct_tools_registered_and_routed() -> None:
    for name in ("whatsapp_list_chats", "whatsapp_read_messages", "whatsapp_send_message"):
        t = tool_registry.get(name)
        assert t is not None, f"Missing tool: {name}"
        assert t.executor in ("device", "server"), f"Invalid DB executor on {name}: {t.executor}"

    # التحقق من أن جميع أدوات الإنتاج تلتزم بقيد قاعدة البيانات executor IN ('device','server')
    for tool in tool_registry.list_tools(include_mocks=False):
        assert tool.executor in ("device", "server"), (
            f"Tool {tool.name} violates actions.executor CHECK constraint: {tool.executor}"
        )

    decision = route_request("اعرض لي آخر رسائل واتساب وأرسل لوليد")
    assert "inbox" in decision.categories
    assert "reply" in decision.categories


@pytest.mark.asyncio
async def test_all_hitl_send_tools_insert_cleanly_into_sqlite() -> None:
    """اختبار إنشاء بطاقات HITL الفعلية في SQLite لكل أدوات الإرسال (واتساب/بريد/متصفح/LinkedIn)."""
    from app.api.email_accounts import load_email_accounts, save_email_accounts

    # تهيئة حساب بريد مؤقت على قواعد البيانات الفارغة (مثل بيئة CI)
    async with async_session_factory() as session:
        existing_accs = await load_email_accounts(session)
        added_temp = False
        if not existing_accs:
            await save_email_accounts(
                session,
                [
                    {
                        "id": "eml_ci_test",
                        "label": "CI Test Mail",
                        "provider": "gmail",
                        "email": "ci@example.com",
                        "imap_host": "imap.gmail.com",
                        "imap_port": 993,
                        "smtp_host": "smtp.gmail.com",
                        "smtp_port": 465,
                        "smtp_ssl": True,
                    }
                ],
            )
            await session.commit()
            added_temp = True

    ctx = {"device_id": "web_owner", "tainted": True, "conversation_id": "conv_hitl_check"}
    cases = [
        ("whatsapp_send_message", {"recipient": "966551234567", "message": "السلام عليكم"}),
        ("email_send", {"to": "test@example.com", "subject": "تجربة", "body": "مرحباً"}),
        (
            "browser_send_message",
            {"platform": "whatsapp_web", "recipient": "وليد", "message": "أهلاً"},
        ),
        (
            "linkedin_apply_assist",
            {"job_url": "https://www.linkedin.com/jobs/view/123", "job_title": "Engineer"},
        ),
    ]
    try:
        for tool_name, raw_args in cases:
            tool = tool_registry.get(tool_name)
            assert tool is not None
            validated = tool.args_model.model_validate(raw_args)
            res = await tool.run(validated, ctx=ctx)
            assert res.get("status") == "PENDING_APPROVAL", f"{tool_name} failed: {res}"
            assert res.get("action_id")
    finally:
        if added_temp:
            async with async_session_factory() as session:
                await save_email_accounts(session, [])
                await session.commit()


def test_whatsapp_dm_policy_and_saudi_phone_normalization() -> None:
    assert normalize_phone_digits("0551234567") == "966551234567"
    assert normalize_phone_digits("+966 55 123 4567") == "966551234567"
    assert normalize_phone_digits("00966551234567") == "966551234567"

    cfg_allow = {"dm_policy": "allowlist", "allowed_users": ["0551234567"]}
    assert is_sender_allowed("966551234567", "966551234567@s.whatsapp.net", cfg_allow) is True
    assert is_sender_allowed("966500000000", "966500000000@s.whatsapp.net", cfg_allow) is False

    assert is_sender_allowed("966500000000", "x@s.whatsapp.net", {"dm_policy": "open"}) is True
    assert (
        is_sender_allowed("966551234567", "966551234567@s.whatsapp.net", {"dm_policy": "disabled"})
        is False
    )


@pytest.mark.asyncio
async def test_whatsapp_config_and_webhook_redaction_api() -> None:
    app.dependency_overrides[require_web_auth] = lambda: "web_owner"
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            # 1. حفظ إعدادات Cloud API + allowlist مع تشفير التوكن في SecretVault
            r = await c.post(
                "/v1/channels/whatsapp/config",
                json={
                    "enabled": True,
                    "mode": "cloud_api",
                    "dm_policy": "allowlist",
                    "allowed_users": ["0551234567"],
                    "cloud_access_token": "EAAG_TEST_SECRET_TOKEN_123456",
                    "cloud_phone_number_id": "1092837465",
                    "cloud_graph_version": "v21.0",
                },
            )
            assert r.status_code == 200
            body = r.json()
            assert body["config"]["mode"] == "cloud_api"
            assert body["config"]["dm_policy"] == "allowlist"

            async with async_session_factory() as session:
                tok = await SecretVault.get_secret(session, "whatsapp_cloud_access_token")
                assert tok == "EAAG_TEST_SECRET_TOKEN_123456"

            # 2. رفض Webhook بدون مفتاح سري صحيح
            r_unauth = await c.post(
                "/v1/channels/whatsapp/webhook-bridge",
                json={"id": "m1", "jid": "966551234567@s.whatsapp.net", "text": "مرحبا"},
            )
            assert r_unauth.status_code == 401

            # 3. قبول رسالة عادية من رقم مسموح وحجب رسالة تحتوي OTP (R-09)
            import uuid

            uid = uuid.uuid4().hex[:8]
            r_ok = await c.post(
                "/v1/channels/whatsapp/webhook-bridge",
                headers={"X-Bridge-Secret": whatsapp_bridge.bridge_secret},
                json={
                    "id": f"wa_test_ok_{uid}",
                    "jid": "966551234567@s.whatsapp.net",
                    "phone": "966551234567",
                    "sender_name": "أحمد",
                    "text": "السلام عليكم متى الاجتماع؟",
                },
            )
            assert r_ok.status_code == 200
            assert r_ok.json()["handled"] == "ingested"

            r_otp = await c.post(
                "/v1/channels/whatsapp/webhook-bridge",
                headers={"X-Bridge-Secret": whatsapp_bridge.bridge_secret},
                json={
                    "id": f"wa_test_otp_{uid}",
                    "jid": "966551234567@s.whatsapp.net",
                    "phone": "966551234567",
                    "sender_name": "البنك",
                    "text": "رمز التحقق OTP الخاص بك هو 849201 لا تشاركه",
                },
            )
            assert r_otp.status_code == 200
            ev_id = r_otp.json()["event_id"]
            async with async_session_factory() as session:
                ev = await session.scalar(select(Event).where(Event.id == ev_id))
                assert ev is not None
                assert ev.content is None  # R-09: لا يُخزن رمز OTP أبداً

            # 4. تعطيل القناة بعد الاختبار لنظافة الحالة
            await c.post(
                "/v1/channels/whatsapp/config",
                json={"enabled": False, "mode": "bridge", "dm_policy": "allowlist"},
            )
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_live_node_whatsapp_bridge_http_server(tmp_path: Path) -> None:
    """اختبار تشغيل حقيقي لعملية Node.js لجسر واتساب والتحقق من /health و /status و /chats والمصادقة."""
    node_bin = whatsapp_bridge.resolve_node_binary()
    script = whatsapp_bridge.resolve_bridge_script()
    if not node_bin or not script or not (script.parent / "node_modules").is_dir():
        pytest.skip("Node.js or bridge/whatsapp/node_modules not installed in this test runner")

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]

    secret = "test_bridge_secret_xyz"
    env = dict(os.environ)
    env["SANAD_WA_HOST"] = "127.0.0.1"
    env["SANAD_WA_PORT"] = str(port)
    env["SANAD_WA_SECRET"] = secret
    env["SANAD_WA_AUTH_DIR"] = str(tmp_path / "wa_auth")

    proc = subprocess.Popen(
        [node_bin, str(script)],
        cwd=str(script.parent),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    try:
        base = f"http://127.0.0.1:{port}"
        healthy = False
        async with httpx.AsyncClient(timeout=3.0) as client:
            for _ in range(30):
                try:
                    r = await client.get(f"{base}/health")
                    if r.status_code == 200:
                        healthy = True
                        break
                except Exception:  # noqa: BLE001
                    pass
                await asyncio.sleep(0.2)

            assert healthy, "WhatsApp bridge HTTP server failed to start"

            # التحقق من رفض الوصول بدون X-Bridge-Secret
            r_no_auth = await client.get(f"{base}/status")
            assert r_no_auth.status_code == 401

            # التحقق من الاستجابة الصحيحة بالمفتاح السري
            r_status = await client.get(f"{base}/status", headers={"X-Bridge-Secret": secret})
            assert r_status.status_code == 200
            st = r_status.json()
            assert st["ok"] is True
            assert st["state"] == "disconnected"

            r_chats = await client.get(f"{base}/chats", headers={"X-Bridge-Secret": secret})
            assert r_chats.status_code == 200
            assert r_chats.json()["ok"] is True
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
