"""اختبارات المعلم الثالث والنهائي (v5.0.0 — Telegram Bidirectional HITL + Automated Evals)."""

import json
import sys
import uuid
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import select

from app.core.channels.telegram_business import (
    TELEGRAM_CONFIG_KEY,
    handle_telegram_update,
    send_telegram_hitl_card,
)
from app.core.hitl.engine import hitl_engine
from app.core.safety.sandbox import SecretVault
from app.db.base import async_session_factory
from app.db.models import Action, Setting
from app.tools.mcp_tools import McpInvokeTool
from app.version import APP_VERSION

SERVER_ROOT = Path(__file__).resolve().parents[2]
if str(SERVER_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVER_ROOT))

from eval.run_eval import run_all_evals  # noqa: E402


async def _configure_telegram(session: Any, owner_chat_id: str) -> None:
    await SecretVault.set_secret(session, "telegram_bot_token", "fake_tg_bot_tok", scope="channel")
    cfg = json.dumps({"enabled": True, "owner_chat_id": owner_chat_id})
    row = await session.scalar(select(Setting).where(Setting.key == TELEGRAM_CONFIG_KEY))
    if row:
        row.value_json = cfg
    else:
        session.add(
            Setting(key=TELEGRAM_CONFIG_KEY, value_json=cfg, updated_at="2026-12-29T00:00:00+00:00")
        )
    await session.flush()


@pytest.mark.asyncio
async def test_telegram_hitl_card_inline_buttons_for_t2_and_readonly_for_t3() -> None:
    sent_payloads: list[dict[str, Any]] = []

    async def fake_post(url: str, json: dict[str, Any], **kwargs: Any) -> MagicMock:
        sent_payloads.append(json)
        m = MagicMock()
        m.status_code = 200
        return m

    fake_http = MagicMock()
    fake_http.__aenter__ = AsyncMock(return_value=fake_http)
    fake_http.__aexit__ = AsyncMock(return_value=None)
    fake_http.post = AsyncMock(side_effect=fake_post)

    async with async_session_factory() as session:
        await _configure_telegram(session, "777001")
        a2 = await hitl_engine.create_action(
            session=session,
            device_id="web_owner",
            tool=McpInvokeTool(),
            args_dict={
                "server_id": "s1",
                "tool_name": "create_item",
                "arguments": {},
                "text": "hi",
            },
            risk_tier_override=2,
        )
        a3 = await hitl_engine.create_action(
            session=session,
            device_id="web_owner",
            tool=McpInvokeTool(),
            args_dict={
                "server_id": "s1",
                "tool_name": "delete_item",
                "arguments": {},
                "text": "bye",
            },
            risk_tier_override=3,
        )
        await session.commit()

        with patch("app.core.channels.telegram_business.httpx.AsyncClient", return_value=fake_http):
            assert await send_telegram_hitl_card(session, a2, {"title": "T2"}) is True
            assert await send_telegram_hitl_card(session, a3, {"title": "T3"}) is True

    assert "reply_markup" in sent_payloads[0]
    assert "reply_markup" not in sent_payloads[1]


@pytest.mark.asyncio
async def test_telegram_callback_security_and_tier2_execution() -> None:
    async with async_session_factory() as session:
        await _configure_telegram(session, "999111")
        tool = McpInvokeTool()
        a_t2 = await hitl_engine.create_action(
            session=session,
            device_id="web_owner",
            tool=tool,
            args_dict={
                "server_id": f"srv_{uuid.uuid4().hex[:5]}",
                "tool_name": "create_note",
                "arguments": {"title": "Test"},
                "text": "Create note",
            },
            risk_tier_override=2,
        )
        a_t3 = await hitl_engine.create_action(
            session=session,
            device_id="web_owner",
            tool=tool,
            args_dict={
                "server_id": "srv_t3",
                "tool_name": "delete_note",
                "arguments": {},
                "text": "Delete note",
            },
            risk_tier_override=3,
        )
        await session.commit()

        # 1. Unauthorized sender rejected
        res_unauth = await handle_telegram_update(
            session,
            {
                "callback_query": {
                    "id": "cb1",
                    "from": {"id": 111222},
                    "message": {"chat": {"id": 111222}},
                    "data": f"hitl:APPROVE:{a_t2.id}:{a_t2.version}:{a_t2.args_hash[:12]}",
                }
            },
        )
        assert res_unauth["handled"] == "unauthorized_callback"

        # 2. Hash mismatch rejected
        res_hash = await handle_telegram_update(
            session,
            {
                "callback_query": {
                    "id": "cb2",
                    "from": {"id": 999111},
                    "message": {"chat": {"id": 999111}},
                    "data": f"hitl:APPROVE:{a_t2.id}:{a_t2.version}:deadbeef0000",
                }
            },
        )
        assert res_hash["handled"] == "hash_mismatch"

        # 3. Tier 3 cannot be approved via Telegram
        res_t3 = await handle_telegram_update(
            session,
            {
                "callback_query": {
                    "id": "cb3",
                    "from": {"id": 999111},
                    "message": {"chat": {"id": 999111}},
                    "data": f"hitl:APPROVE:{a_t3.id}:{a_t3.version}:{a_t3.args_hash[:12]}",
                }
            },
        )
        assert res_t3["handled"] == "tier3_requires_biometric_app"

        # 4. Authorized owner approves Tier 2 action cleanly
        fake_http = MagicMock()
        fake_http.__aenter__ = AsyncMock(return_value=fake_http)
        fake_http.__aexit__ = AsyncMock(return_value=None)
        fake_http.post = AsyncMock(return_value=MagicMock(status_code=200))

        with (
            patch(
                "app.core.mcp.client.mcp_client.call_tool",
                new=AsyncMock(return_value={"ok": True, "output": "done"}),
            ),
            patch("app.core.channels.telegram_business.httpx.AsyncClient", return_value=fake_http),
        ):
            res_ok = await handle_telegram_update(
                session,
                {
                    "callback_query": {
                        "id": "cb4",
                        "from": {"id": 999111},
                        "message": {"chat": {"id": 999111}},
                        "data": f"hitl:APPROVE:{a_t2.id}:{a_t2.version}:{a_t2.args_hash[:12]}",
                    }
                },
            )
        assert res_ok["handled"] == "hitl_callback"
        assert res_ok["status"] == "EXECUTED"
        refreshed = await session.get(Action, a_t2.id)
        assert refreshed is not None and refreshed.status == "EXECUTED"


@pytest.mark.asyncio
async def test_automated_eval_suite_passes() -> None:
    report = await run_all_evals()
    assert report["passed"] is True
    assert report["overall_score"] >= 0.95
    assert APP_VERSION == "5.1.0"
