"""اختبارات المراحل 3 إلى 7: الذاكرة، الجدولة الطبيعية، المهارات، القنوات، المتصفح، والتحديث الآمن."""

import sqlite3
import tempfile
from datetime import UTC, datetime
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.channels.telegram_business import is_within_24h_reply_window
from app.core.crypto import mint_jwt_access_token
from app.core.scheduler.nl_parser import parse_natural_schedule
from app.main import app


def test_natural_language_schedule_parser_ar_and_en() -> None:
    """التحقق من تحليل عبارات الجدولة الطبيعية بالعربية والإنجليزية."""
    fixed_now = datetime(2026, 12, 22, 6, 0, 0, tzinfo=UTC)  # 09:00 Asia/Riyadh (Tuesday)

    p1 = parse_natural_schedule("بعد 30 دقيقة", now_utc=fixed_now)
    assert p1.recurrence is None
    assert "30" in p1.summary_ar

    p2 = parse_natural_schedule("كل أحد الساعة 9 صباحاً", now_utc=fixed_now)
    assert p2.recurrence == "weekly:6"

    p3 = parse_natural_schedule("كل يوم الساعة 7:30 صباحاً", now_utc=fixed_now)
    assert p3.recurrence == "daily"

    p4 = parse_natural_schedule("بكرة الساعة 10 مساءً", now_utc=fixed_now)
    assert p4.recurrence is None


def test_telegram_business_24h_window_enforcement() -> None:
    """التحقق من فرض نافذة الـ 24 ساعة الرسمية لبوتات أعمال تيليجرام."""
    now = datetime(2026, 12, 22, 12, 0, 0, tzinfo=UTC)
    assert is_within_24h_reply_window("2026-12-22T08:00:00+00:00", now_utc=now) is True
    assert is_within_24h_reply_window("2026-12-20T10:00:00+00:00", now_utc=now) is False


@pytest.mark.asyncio
async def test_workspace_memory_skills_channels_browser_and_pwa() -> None:
    """اختبار تكامل شامل لنقاط نهاية الويب PWA والذاكرة والمهارات والقنوات والمتصفح."""
    token, _ = mint_jwt_access_token(device_id="web_owner")
    headers = {"Authorization": f"Bearer {token}"}
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://localhost:8000") as client:
        # 1. الويب PWA مبنية وتُقدم محلياً مع manifest.json و sw.js
        r_idx = await client.get("/")
        assert r_idx.status_code == 200
        assert 'dir="rtl"' in r_idx.text

        r_man = await client.get("/manifest.json")
        assert r_man.status_code == 200
        assert r_man.json()["short_name"] == "سند"

        # 2. إدارة الذاكرة الدائمة (إنشاء -> تعديل -> حذف)
        r_m = await client.post(
            "/v1/workspace/memories",
            headers=headers,
            json={"category": "preference", "content": "أفضّل الاجتماعات الصباحية"},
        )
        assert r_m.status_code == 201
        mem_id = r_m.json()["id"]

        r_upd = await client.put(
            f"/v1/workspace/memories/{mem_id}",
            headers=headers,
            json={"content": "أفضّل الاجتماعات الساعة 10 صباحاً"},
        )
        assert r_upd.status_code == 200

        r_del = await client.delete(f"/v1/workspace/memories/{mem_id}", headers=headers)
        assert r_del.status_code == 200

        # 3. المهارات المقترحة لا تُفعّل إلا بالموافقة الصريحة
        r_sk = await client.post(
            "/v1/workspace/skills/propose",
            headers=headers,
            json={
                "name": "ملخص فواتير الشهر",
                "description": "استخراج الفواتير وتلخيصها",
                "steps": [{"action": "search_inbox", "query": "فاتورة"}],
            },
        )
        assert r_sk.status_code == 201
        assert r_sk.json()["status"] == "PENDING_APPROVAL"
        sk_id = r_sk.json()["id"]

        r_sk_dec = await client.post(
            f"/v1/workspace/skills/{sk_id}/decide",
            headers=headers,
            json={"decision": "APPROVE"},
        )
        assert r_sk_dec.status_code == 200
        assert r_sk_dec.json()["status"] == "APPROVED"

        # 4. WhatsApp Web الاختياري يرفض التفعيل بدون إقرار تحذير الحظر
        r_wa_fail = await client.post(
            "/v1/channels/whatsapp-web/config",
            headers=headers,
            json={"enabled": True, "tos_ban_warning_accepted": False},
        )
        assert r_wa_fail.status_code == 400

        # 5. متصفح سند يحجب الوصول للشبكة الداخلية (SSRF)
        r_ssrf = await client.post(
            "/v1/browser/navigate",
            headers=headers,
            json={"url": "http://127.0.0.1:8000/v1/web/models"},
        )
        assert r_ssrf.status_code == 403

        # 6. عداد الاستهلاك والـ Tokens
        r_usage = await client.get("/v1/workspace/usage", headers=headers)
        assert r_usage.status_code == 200
        assert "today" in r_usage.json()

        # 7. الإضافات والتطبيقات (Google / Microsoft / Telegram / LinkedIn / MCP) مع تشفير الأسرار
        r_ints = await client.get("/v1/integrations", headers=headers)
        assert r_ints.status_code == 200
        ids = {item["id"] for item in r_ints.json()}
        assert {"google_workspace", "microsoft_365", "whatsapp", "telegram", "linkedin"}.issubset(
            ids
        )

        r_cfg = await client.post(
            "/v1/integrations/google_workspace/configure",
            headers=headers,
            json={
                "enabled": True,
                "values": {
                    "account_email": "owner@example.com",
                    "client_id": "cid-123",
                    "client_secret": "super-secret-value-xyz",
                },
            },
        )
        assert r_cfg.status_code == 200
        assert r_cfg.json()["connected"] is True

        # التأكد من عدم تسريب السر في قائمة الإضافات
        r_ints_after = await client.get("/v1/integrations", headers=headers)
        assert "super-secret-value-xyz" not in r_ints_after.text
        gw = next(i for i in r_ints_after.json() if i["id"] == "google_workspace")
        assert gw["connected"] is True
        assert gw["account_hint"] == "owner@example.com"

        r_disc = await client.delete("/v1/integrations/google_workspace", headers=headers)
        assert r_disc.status_code == 200
        assert r_disc.json()["connected"] is False

        # 8. معالج الإعداد الأولي (Setup Wizard) + حساب المدير + مشاركة Web Client
        from sqlalchemy import delete

        from app.db.base import async_session_factory
        from app.db.models import Setting

        async with async_session_factory() as s_clean:
            await s_clean.execute(
                delete(Setting).where(Setting.key.in_(["sanad_admin_account", "sanad_host_config"]))
            )
            await s_clean.commit()

        r_st = await client.get("/v1/setup/status")
        assert r_st.status_code == 200
        assert r_st.json()["completed"] is False

        r_adm = await client.post(
            "/v1/setup/admin",
            json={"username": "owner", "password": "StrongPassword123"},
        )
        assert r_adm.status_code == 201
        assert r_adm.json()["username"] == "owner"

        r_bad_login = await client.post(
            "/v1/auth/login",
            json={"username": "owner", "password": "wrong"},
        )
        assert r_bad_login.status_code == 401

        r_ok_login = await client.post(
            "/v1/auth/login",
            json={"username": "owner", "password": "StrongPassword123"},
        )
        assert r_ok_login.status_code == 200
        adm_headers = {"Authorization": f"Bearer {r_ok_login.json()['access_token']}"}

        r_pref = await client.post(
            "/v1/setup/preferences",
            headers=adm_headers,
            json={
                "language": "ar",
                "web_client_sharing": True,
                "public_url": "https://sanad.example.com",
            },
        )
        assert r_pref.status_code == 200
        assert r_pref.json()["web_client_sharing"] is True

        r_done = await client.post("/v1/setup/complete", headers=adm_headers)
        assert r_done.status_code == 200
        assert r_done.json()["completed"] is True


def test_safe_updater_backup_and_rollback() -> None:
    """التحقق من النسخ الاحتياطي التلقائي والاسترجاع (Rollback) عند فشل التحديث."""
    import importlib.util
    import sys

    spec = importlib.util.spec_from_file_location(
        "safe_update", Path(__file__).resolve().parents[3] / "scripts" / "safe_update.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    tmp = Path(tempfile.mkdtemp(prefix="sanad_upd_"))
    db = tmp / "test.db"
    conn = sqlite3.connect(str(db))
    conn.execute("CREATE TABLE items (v TEXT)")
    conn.execute("INSERT INTO items VALUES ('original')")
    conn.commit()
    conn.close()

    # محاكاة فشل الترحيل -> يجب أن يعيد False ويحفظ البيانات الأصلية
    ok = mod.run_safe_update(db, tmp / "backups", [sys.executable, "-c", "import sys; sys.exit(1)"])
    assert ok is False

    conn2 = sqlite3.connect(str(db))
    val = conn2.execute("SELECT v FROM items").fetchone()[0]
    conn2.close()
    assert val == "original"
