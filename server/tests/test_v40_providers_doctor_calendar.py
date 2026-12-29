"""اختبارات الإصدار 4.0.0: دليل 24+ مزود (OmniRoute وCLI المحليين)، System Doctor، التقويم، والإيجاز الموحد."""

from __future__ import annotations

import json

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.security import require_web_auth
from app.core.briefing.engine import generate_briefing
from app.core.llm.cli_providers import (
    PROVIDER_CATALOG,
    _build_cli_command,
    _extract_claude_stream_text,
    discover_local_providers,
    resolve_cli_provider,
)
from app.db.base import async_session_factory
from app.main import app
from app.tools.calendar import (
    CalendarCreateArgs,
    CalendarCreateTool,
    CalendarListArgs,
    CalendarListTool,
)
from app.version import APP_VERSION


def test_provider_catalog_has_cloud_gateways_and_clis() -> None:
    ids = {p["id"] for p in PROVIDER_CATALOG}
    assert len(PROVIDER_CATALOG) >= 22
    assert {"omniroute", "ollama", "lmstudio", "litellm"}.issubset(ids)
    assert {"cli_claude", "cli_opencode", "cli_gemini", "cli_codex"}.issubset(ids)
    assert {
        "openai",
        "anthropic",
        "gemini",
        "deepseek",
        "openrouter",
        "groq",
        "xai",
        "mistral",
    }.issubset(ids)


def test_cli_provider_resolution_and_command_builder() -> None:
    assert resolve_cli_provider("cli_claude", "") == "cli_claude"
    assert resolve_cli_provider("openai_compat", "cli://opencode") == "cli_opencode"
    assert resolve_cli_provider("openai_compat", "https://api.openai.com/v1") is None

    cmd, stdin_txt = _build_cli_command("cli_claude", "/usr/bin/claude", "sonnet", "sys", "hello")
    assert cmd[:4] == ["/usr/bin/claude", "-p", "--output-format", "stream-json"]
    assert "--model" in cmd and "sonnet" in cmd
    assert stdin_txt == "hello"

    cmd_oc, stdin_oc = _build_cli_command("cli_opencode", "/usr/bin/opencode", "default", "", "hi")
    assert cmd_oc[:2] == ["/usr/bin/opencode", "run"]
    assert stdin_oc is None


def test_claude_stream_json_delta_extraction() -> None:
    line1 = json.dumps(
        {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "مرحباً "}}
    )
    delta1, n1 = _extract_claude_stream_text(line1, 0)
    assert delta1 == "مرحباً "
    assert n1 == len("مرحباً ")

    line2 = json.dumps(
        {"type": "assistant", "message": {"content": [{"type": "text", "text": "مرحباً بك"}]}}
    )
    delta2, n2 = _extract_claude_stream_text(line2, n1)
    assert delta2 == "بك"
    assert n2 == len("مرحباً بك")


@pytest.mark.asyncio
async def test_discover_local_providers_structure() -> None:
    res = await discover_local_providers()
    assert "gateways" in res
    assert "clis" in res
    assert any(g["id"] == "omniroute" for g in res["gateways"])
    assert any(c["id"] == "cli_claude" for c in res["clis"])


@pytest.mark.asyncio
async def test_web_catalog_discover_and_system_doctor_endpoints() -> None:
    app.dependency_overrides[require_web_auth] = lambda: "test_admin"
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            r_cat = await client.get("/v1/web/providers/catalog")
            assert r_cat.status_code == 200
            assert r_cat.json()["count"] >= 22

            r_disc = await client.get("/v1/web/providers/discover")
            assert r_disc.status_code == 200
            assert "gateways" in r_disc.json()

            r_doc = await client.get("/v1/system/doctor")
            assert r_doc.status_code == 200
            doc = r_doc.json()
            assert doc["version"] == APP_VERSION
            assert doc["overall"] in ("ok", "warn", "error")
            check_ids = {c["id"] for c in doc["checks"]}
            assert {"database", "llm", "whatsapp"}.issubset(check_ids)
    finally:
        app.dependency_overrides.pop(require_web_auth, None)


@pytest.mark.asyncio
async def test_calendar_local_roundtrip_and_unified_briefing() -> None:
    async with async_session_factory() as session:
        create_tool = CalendarCreateTool()
        list_tool = CalendarListTool()

        created = await create_tool.run(
            CalendarCreateArgs(
                title="اجتماع مراجعة سند v4",
                start_time="2099-05-01T10:00:00+00:00",
                end_time="2099-05-01T11:00:00+00:00",
            ),
            {"device_id": "test_dev", "session": session},
        )
        assert created["status"] == "created"

        listed = await list_tool.run(
            CalendarListArgs(days_ahead=36500),
            {"device_id": "test_dev", "session": session},
        )
        assert "local" in listed["sources"]
        assert listed["count"] >= 1

        briefing = await generate_briefing(kind="on_demand", session=session)
        assert "إيجاز فوري" in briefing.rendered_text
        # التأكد من خلو الإيجاز من الرموز التعبيرية (0% AI tropes)
        assert "🌅" not in briefing.rendered_text
        assert "⚡" not in briefing.rendered_text
