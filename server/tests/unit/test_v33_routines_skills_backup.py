"""اختبارات v3.3: الروتين التلقائي وإعادة الجدولة، حقن المهارات المعتمدة، والنسخ الاحتياطي ZIP."""

from __future__ import annotations

import io
import zipfile
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.security import require_web_auth
from app.core.agent.context import assemble_agent_context
from app.db.base import async_session_factory
from app.main import app
from app.tools.registry import tool_registry
from app.workers.jobs_dispatcher import compute_next_run_at


def test_recurring_schedule_computation() -> None:
    past = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
    nxt_daily = compute_next_run_at(past, "daily")
    assert nxt_daily is not None
    assert datetime.fromisoformat(nxt_daily) > datetime.now(UTC)

    nxt_hourly = compute_next_run_at(past, "hourly")
    assert nxt_hourly is not None
    assert datetime.fromisoformat(nxt_hourly) > datetime.now(UTC)

    nxt_weekly = compute_next_run_at(past, "weekly:0")
    assert nxt_weekly is not None
    assert datetime.fromisoformat(nxt_weekly) > datetime.now(UTC) + timedelta(days=5)

    assert compute_next_run_at(past, None) is None


def test_v33_tools_registered() -> None:
    for name in ("schedule_routine", "propose_skill"):
        t = tool_registry.get(name)
        assert t is not None
        assert t.executor == "server"


@pytest.mark.asyncio
async def test_routines_skills_injection_and_backup_zip() -> None:
    app.dependency_overrides[require_web_auth] = lambda: "web_owner"
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            # 1. إنشاء وحذف روتين تلقائي باللغة الطبيعية
            r_job = await c.post(
                "/v1/workspace/jobs/schedule",
                json={
                    "kind": "routine",
                    "title": "روتين صباحي اختباري",
                    "schedule_text": "كل يوم الساعة 8 صباحاً",
                    "prompt": "لخص الإيميلات والرسائل المهمة",
                },
            )
            assert r_job.status_code == 201
            jid = r_job.json()["id"]
            assert r_job.json()["kind"] == "routine"
            assert r_job.json()["recurrence"] == "daily"

            r_del = await c.delete(f"/v1/workspace/jobs/{jid}")
            assert r_del.status_code == 200

            # 2. اقتراح واعتماد مهارة والتحقق من حقنها تلقائياً في سياق الوكيل
            r_sk = await c.post(
                "/v1/workspace/skills/propose",
                json={
                    "name": "مهارة تلخيص تنفيذي",
                    "description": "تلخيص الرسائل في 3 نقاط حاسمة",
                    "steps": [{"step": 1, "instruction": "ابدأ بالقرار المطلوب"}],
                },
            )
            assert r_sk.status_code == 201
            sk_id = r_sk.json()["id"]
            r_app = await c.post(
                f"/v1/workspace/skills/{sk_id}/decide",
                json={"decision": "APPROVE"},
            )
            assert r_app.status_code == 200

            async with async_session_factory() as session:
                msgs = await assemble_agent_context(
                    user_query="لخص لي اليوم",
                    device_id="web_owner",
                    session=session,
                )
            assert "مهارة تلخيص تنفيذي" in msgs[0]["content"]

            # 3. تنزيل النسخة الاحتياطية ZIP والتحقق من سلامتها
            r_bkp = await c.get("/v1/system/backup")
            assert r_bkp.status_code == 200
            assert r_bkp.headers.get("content-type") == "application/zip"
            with zipfile.ZipFile(io.BytesIO(r_bkp.content), "r") as zf:
                names = zf.namelist()
                assert "backup_meta.json" in names
    finally:
        app.dependency_overrides.clear()
