"""اختبارات حقيقية لقدرات سند v3.0: البريد المتعدد، صيّاد الوظائف، أدوات المتصفح، وموجّه النية."""

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.jobs import score_job_against_cv
from app.api.security import require_web_auth
from app.core.agent.router import route_request
from app.main import app
from app.tools.registry import tool_registry


def test_v3_tools_registered_and_routed() -> None:
    for tool_name in (
        "email_list_recent",
        "email_search",
        "email_read",
        "email_send",
        "browser_open",
        "browser_read",
        "browser_interact",
        "browser_show_live",
        "browser_send_message",
        "jobs_search",
        "jobs_news",
        "linkedin_apply_assist",
    ):
        assert tool_registry.get(tool_name) is not None, f"Missing tool: {tool_name}"

    assert "email" in route_request("عطني ملخص الإيميلات اليوم").categories
    assert "jobs" in route_request("ابحث لي عن وظائف تناسب سيرتي الذاتية في LinkedIn").categories
    assert "browser" in route_request("افتح واتساب ويب واقرأ آخر رسالة").categories
    assert "browser" in route_request("رد على أحمد").categories


def test_cv_matching_score() -> None:
    cv = {
        "target_titles": ["مهندس برمجيات", "Python Developer"],
        "skills": ["Python", "FastAPI", "React", "Docker"],
    }
    high_score, matched = score_job_against_cv(
        "Senior Python Developer (FastAPI & Docker)", "Riyadh", cv
    )
    low_score, _ = score_job_against_cv("محاسب مالي", "الدمام", cv)
    assert high_score > low_score
    assert "python" in matched and "fastapi" in matched


@pytest.mark.asyncio
async def test_email_accounts_and_jobs_profile_api() -> None:
    app.dependency_overrides[require_web_auth] = lambda: "web_owner"
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            # 1. إضافة واستعراض وحذف حساب بريد متعدد
            r = await c.post(
                "/v1/email/accounts",
                json={
                    "label": "Gmail الشخصي",
                    "provider": "gmail",
                    "email": "test.user@gmail.com",
                    "password": "app-password-demo",
                },
            )
            assert r.status_code == 200
            acc_id = r.json()["account"]["id"]
            listed = (await c.get("/v1/email/accounts")).json()
            assert any(a["id"] == acc_id for a in listed["accounts"])
            assert "gmail" in listed["presets"]
            assert (await c.delete(f"/v1/email/accounts/{acc_id}")).status_code == 200

            # 2. حفظ واسترجاع الملف المهني والسيرة الذاتية + الوظائف المحفوظة
            r_cv = await c.put(
                "/v1/jobs/profile",
                json={
                    "full_name": "وليد",
                    "target_titles": ["مهندس برمجيات", "AI Engineer"],
                    "skills": ["Python", "FastAPI", "Kotlin", "React"],
                    "locations": ["الرياض", "عن بُعد"],
                    "experience_years": 4,
                    "cv_text": "خبرة 4 سنوات في تطوير تطبيقات بايثون وأندرويد.",
                },
            )
            assert r_cv.status_code == 200
            prof = (await c.get("/v1/jobs/profile")).json()
            assert prof["full_name"] == "وليد"
            assert "Python" in prof["skills"]

            r_save = await c.post(
                "/v1/jobs/saved",
                json={
                    "title": "Python Backend Engineer",
                    "company": "Tech SA",
                    "source": "LinkedIn",
                    "url": "https://www.linkedin.com/jobs/view/123456",
                    "location": "الرياض",
                    "match_score": 92,
                },
            )
            assert r_save.status_code == 200
            jid = r_save.json()["job"]["id"]
            saved = (await c.get("/v1/jobs/saved")).json()
            assert any(j["id"] == jid for j in saved)
            assert (await c.delete(f"/v1/jobs/saved/{jid}")).status_code == 200
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_web_cookie_file_upload_no_401() -> None:
    """التأكد من أن رفع الملفات في محادثة الويب عبر جلسة الويب ينجح بـ 201 ويستخرج النص."""
    from app.api.deps import get_authenticated_actor

    app.dependency_overrides[get_authenticated_actor] = lambda: "web_owner"
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            res = await c.post(
                "/v1/files/upload",
                files={"file": ("notes.txt", b"Hello Sanad v3.1", "text/plain")},
            )
            assert res.status_code == 201
            data = res.json()
            assert data["filename"] == "notes.txt"
            assert "Hello Sanad v3.1" in (data.get("extracted_text") or "")
    finally:
        app.dependency_overrides.clear()
