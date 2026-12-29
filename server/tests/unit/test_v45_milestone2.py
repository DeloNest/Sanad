"""اختبارات شاملة لميزات المعلم الثاني (v4.5.0 — MCP، Hybrid RAG، Vision، Parallel Tier-0، Multi-Search)."""

import asyncio
import json
import uuid
from collections.abc import AsyncGenerator
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel

from app.api.deps import get_authenticated_actor
from app.api.security import require_web_auth
from app.core.agent.loop import AgentRunner
from app.core.hitl.engine import hitl_engine
from app.core.llm.client import LLMClient, LLMResponse, LLMToolCall
from app.core.llm.profiles import ChainEntry, ModelsConfig, ProfileConfig
from app.core.mcp.client import classify_mcp_tool_tier, save_mcp_servers
from app.core.rag.store import delete_document_chunks, hybrid_search, index_document
from app.db.base import async_session_factory
from app.db.models import Action
from app.main import app
from app.tools.base import BaseTool
from app.tools.mcp_tools import McpInvokeTool, McpInvokeToolArgs
from app.tools.registry import tool_registry
from app.tools.web_search import WebSearchArgs, WebSearchTool
from app.version import APP_VERSION


def test_mcp_tool_risk_tier_classification() -> None:
    assert classify_mcp_tool_tier("list_issues", "List GitHub issues") == 1
    assert classify_mcp_tool_tier("search_notes", "Read obsidian notes") == 1
    assert classify_mcp_tool_tier("create_issue", "Create a new GitHub issue") == 2
    assert classify_mcp_tool_tier("send_message", "Post a Slack message") == 2
    assert classify_mcp_tool_tier("delete_repository", "Remove a repo permanently") == 3
    assert classify_mcp_tool_tier("transfer_funds", "Pay invoice") == 3


@pytest.mark.asyncio
async def test_mcp_invoke_tier1_direct_and_tier2_hitl() -> None:
    srv_id = f"mcp_t_{uuid.uuid4().hex[:6]}"
    async with async_session_factory() as session:
        await save_mcp_servers(
            session,
            [
                {
                    "id": srv_id,
                    "name": "Test MCP",
                    "transport": "http",
                    "url": "https://example.com/mcp",
                    "command": "",
                    "args": [],
                    "allow_local": False,
                    "enabled": True,
                    "discovered_tools": [
                        {"name": "list_docs", "description": "Read docs", "risk_tier": 1},
                        {"name": "create_doc", "description": "Create doc", "risk_tier": 2},
                    ],
                }
            ],
        )
        await session.commit()

        tool = McpInvokeTool()
        # Tier 1: executes directly and wraps in <untrusted>
        with patch(
            "app.tools.mcp_tools.mcp_client.call_tool",
            new=AsyncMock(
                return_value={
                    "ok": True,
                    "server_id": srv_id,
                    "tool_name": "list_docs",
                    "output": '<untrusted source="mcp">doc1</untrusted>',
                }
            ),
        ) as mock_call:
            r1 = await tool.run(
                McpInvokeToolArgs(server_id=srv_id, tool_name="list_docs", arguments={}),
                {"device_id": "web_owner", "session": session},
            )
            assert r1["ok"] is True
            assert "<untrusted" in r1["output"]
            mock_call.assert_awaited_once()

        # Tier 2: creates HITL approval card and executes after approval
        r2 = await tool.run(
            McpInvokeToolArgs(
                server_id=srv_id,
                tool_name="create_doc",
                arguments={"title": "Quarterly Report"},
            ),
            {"device_id": "web_owner", "session": session},
        )
        await session.commit()
        assert r2["status"] == "PENDING_APPROVAL"
        assert r2["risk_tier"] == 2

        action = await session.get(Action, r2["action_id"])
        assert action is not None

        with patch(
            "app.core.mcp.client.mcp_client.call_tool",
            new=AsyncMock(return_value={"ok": True, "output": "created"}),
        ) as mock_exec:
            updated = await hitl_engine.process_decision(
                session=session,
                device_id="web_owner",
                action_id=action.id,
                version=action.version,
                args_hash=action.args_hash,
                decision="APPROVE",
            )
            await session.commit()
            assert updated.status == "EXECUTED"
            mock_exec.assert_awaited_once()


@pytest.mark.asyncio
async def test_mcp_api_crud_and_discover_masks_token() -> None:
    app.dependency_overrides[require_web_auth] = lambda: "web_owner"
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            r = await c.post(
                "/v1/mcp/servers",
                json={
                    "name": "Notion Mock",
                    "transport": "http",
                    "url": "https://example.com/mcp",
                    "token": "secret_bearer_token_12345",
                    "enabled": True,
                },
            )
            assert r.status_code == 201
            srv = r.json()
            assert srv["has_token"] is True
            assert "secret_bearer_token_12345" not in json.dumps(srv)

            fake_resp = MagicMock()
            fake_resp.status_code = 200
            fake_resp.headers = {"content-type": "application/json"}
            fake_resp.text = json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": "1",
                    "result": {
                        "tools": [
                            {"name": "search_pages", "description": "Search workspace"},
                            {"name": "delete_page", "description": "Delete a page"},
                        ]
                    },
                }
            )
            fake_client = MagicMock()
            fake_client.__aenter__ = AsyncMock(return_value=fake_client)
            fake_client.__aexit__ = AsyncMock(return_value=None)
            fake_client.post = AsyncMock(return_value=fake_resp)

            with patch("app.core.mcp.client.httpx.AsyncClient", return_value=fake_client):
                rd = await c.post(f"/v1/mcp/servers/{srv['id']}/discover")
            assert rd.status_code == 200
            tools = rd.json()["tools"]
            assert len(tools) == 2
            tiers = {t["name"]: t["risk_tier"] for t in tools}
            assert tiers["search_pages"] == 1
            assert tiers["delete_page"] == 3

            rdel = await c.delete(f"/v1/mcp/servers/{srv['id']}")
            assert rdel.status_code == 200
    finally:
        app.dependency_overrides.pop(require_web_auth, None)


@pytest.mark.asyncio
async def test_hybrid_rag_index_search_and_auto_index_on_upload() -> None:
    doc_id = f"doc_{uuid.uuid4().hex[:8]}"
    async with async_session_factory() as session:
        count = await index_document(
            session=session,
            file_id=doc_id,
            source_name="سياسة_الإجازات.txt",
            raw_text="يستحق الموظف إجازة سنوية مدتها ثلاثون يوماً مدفوعة الأجر.\n\nيتم رفع طلب الإجازة قبل أسبوعين عبر بوابة الموارد البشرية.",
            workspace="work",
        )
        await session.commit()
        assert count >= 1

        hits = await hybrid_search(session, query="كم مدة الإجازة السنوية؟", workspace="work")
        assert len(hits) >= 1
        assert hits[0]["source_name"] == "سياسة_الإجازات.txt"
        assert "ثلاثون" in hits[0]["content"]

        removed = await delete_document_chunks(session, doc_id)
        await session.commit()
        assert removed == count

    app.dependency_overrides[get_authenticated_actor] = lambda: "web_owner"
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            ru = await c.post(
                "/v1/files/upload",
                files={
                    "file": (
                        f"notes_{uuid.uuid4().hex[:6]}.txt",
                        "خطة إطلاق منتج سند الإصدار الخامس في الرياض.".encode(),
                        "text/plain",
                    )
                },
            )
            assert ru.status_code == 201
            assert ru.json()["indexed_chunks"] >= 1
    finally:
        app.dependency_overrides.pop(get_authenticated_actor, None)


@pytest.mark.asyncio
async def test_anthropic_vision_converts_data_uri_image_blocks() -> None:
    captured_json: dict[str, Any] = {}

    class FakeStreamResp:
        def raise_for_status(self) -> None:
            return None

        async def __aenter__(self) -> "FakeStreamResp":
            return self

        async def __aexit__(self, *exc: Any) -> None:
            return None

        async def aiter_lines(self) -> AsyncGenerator[str, None]:
            yield 'data: {"type":"content_block_delta","delta":{"type":"text_delta","text":"أرى فاتورة"}}'

    def fake_stream(method: str, url: str, **kwargs: Any) -> FakeStreamResp:
        captured_json.update(kwargs.get("json", {}))
        return FakeStreamResp()

    fake_http = MagicMock()
    fake_http.is_closed = False
    fake_http.stream = fake_stream

    cfg = ModelsConfig(
        profiles={
            "reasoner": ProfileConfig(
                chain=[
                    ChainEntry(
                        provider="anthropic",
                        base_url="https://api.anthropic.com",
                        model="claude-sonnet-4-5",
                        api_key="sk-ant-test",
                    )
                ],
                tools=True,
                cloud=True,
            )
        }
    )
    client = LLMClient(config=cfg)
    client._http_client = fake_http

    messages = [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "اقرأ هذه الفاتورة"},
                {"type": "image_url", "image_url": {"url": "data:image/png;base64,iVBORw0KGgo="}},
            ],
        }
    ]
    _ = [ev async for ev in client.chat_stream("reasoner", messages=messages)]
    user_blocks = captured_json["messages"][0]["content"]
    assert user_blocks[0] == {"type": "text", "text": "اقرأ هذه الفاتورة"}
    assert user_blocks[1] == {
        "type": "image",
        "source": {"type": "base64", "media_type": "image/png", "data": "iVBORw0KGgo="},
    }


@pytest.mark.asyncio
async def test_parallel_tier0_tools_run_concurrently_and_preserve_order() -> None:
    started: list[str] = []

    class _EmptyArgs(BaseModel):
        tag: str

    class _SlowT0Tool(BaseTool):
        name: str = "slow_t0_test"
        description: str = "Test Tier 0 tool"
        risk_tier: int = 0
        executor: str = "server"
        returns_untrusted: bool = False
        args_model: type[BaseModel] = _EmptyArgs

        async def run(self, args: BaseModel, ctx: dict[str, Any]) -> dict[str, Any]:
            tag = args.model_dump()["tag"]
            started.append(tag)
            await asyncio.sleep(0.05)
            return {"tag": tag}

    t_name = f"slow_t0_{uuid.uuid4().hex[:6]}"
    fake_tool = _SlowT0Tool()
    fake_tool.name = t_name
    tool_registry.register(fake_tool)

    captured_tool_msgs: list[dict[str, Any]] = []
    call_idx = 0

    async def fake_chat(*args: Any, **kwargs: Any) -> LLMResponse:
        nonlocal call_idx
        call_idx += 1
        if call_idx == 1:
            return LLMResponse(
                text="",
                tool_calls=[
                    LLMToolCall(id="c1", name=t_name, arguments='{"tag":"first"}'),
                    LLMToolCall(id="c2", name=t_name, arguments='{"tag":"second"}'),
                ],
                model_used="mock",
                profile="reasoner",
            )
        for m in kwargs.get("messages", []):
            if m.get("role") == "tool":
                captured_tool_msgs.append(m)
        return LLMResponse(text="تمت القراءة بالتوازي", model_used="mock", profile="reasoner")

    fake_llm = MagicMock()
    fake_llm.chat = AsyncMock(side_effect=fake_chat)
    runner = AgentRunner(llm_client=fake_llm)

    async with async_session_factory() as session:
        reply = await runner.run("web_owner", "اقرأ العنصرين", session=session)
    assert reply == "تمت القراءة بالتوازي"
    assert len(captured_tool_msgs) == 2
    assert json.loads(captured_tool_msgs[0]["content"])["tag"] == "first"
    assert json.loads(captured_tool_msgs[1]["content"])["tag"] == "second"
    assert set(started) == {"first", "second"}


@pytest.mark.asyncio
async def test_web_search_prefers_searxng_and_wraps_untrusted() -> None:
    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.json.return_value = {
        "results": [
            {
                "title": "Sanad AI",
                "url": "https://example.com/sanad",
                "content": "Self-hosted assistant",
            }
        ]
    }
    fake_http = MagicMock()
    fake_http.__aenter__ = AsyncMock(return_value=fake_http)
    fake_http.__aexit__ = AsyncMock(return_value=None)
    fake_http.get = AsyncMock(return_value=fake_resp)

    with (
        patch.dict("os.environ", {"SEARXNG_URL": "https://search.example.com"}),
        patch(
            "app.tools.web_search.validate_outbound_url_async",
            new=AsyncMock(return_value=(True, "ok")),
        ),
        patch("app.tools.web_search.httpx.AsyncClient", return_value=fake_http),
    ):
        res = await WebSearchTool().run(WebSearchArgs(query="Sanad", limit=3), {})

    assert res["provider"] == "searxng"
    assert res["count"] == 1
    assert "<untrusted" in res["results"][0]["title"]
    assert app.version == APP_VERSION
