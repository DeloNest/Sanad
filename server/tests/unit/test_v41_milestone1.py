"""اختبارات شاملة لإصلاحات وترقيات المعلم الأول (v4.1.0 — Phase 0 + Phase 1)."""

import io
import json
import uuid
from collections.abc import AsyncGenerator
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.agent.router import route_request
from app.core.auth.ws_tickets import consume_ws_ticket, issue_ws_ticket
from app.core.crypto import mint_jwt_access_token
from app.core.hitl.engine import hitl_engine
from app.core.llm.client import LLMClient
from app.core.llm.profiles import ChainEntry, ModelsConfig, ProfileConfig
from app.core.safety.sandbox import validate_outbound_url_async
from app.db.base import async_session_factory
from app.db.models import Event
from app.main import app
from app.tools.calendar import CalendarCreateArgs, CalendarCreateTool
from app.tools.email import GmailSendArgs, GmailSendTool
from app.version import APP_VERSION


def _make_minimal_pdf(text: str = "Hello Sanad PDF") -> bytes:
    """إنشاء ملف PDF صالح وأدنى حجم للاختبار المحلي."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("latin-1")
    parts = [
        b"%PDF-1.4\n",
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /Resources << /Font << /F1 4 0 R >> >> /MediaBox [0 0 612 792] /Contents 5 0 R >>\nendobj\n",
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        f"5 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("ascii")
        + stream
        + b"\nendstream\nendobj\n",
    ]
    offsets: list[int] = [0]
    buf = io.BytesIO()
    for i, part in enumerate(parts):
        if i > 0:
            offsets.append(buf.tell())
        buf.write(part)
    xref_pos = buf.tell()
    buf.write(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    buf.write(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.write(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.write(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "ascii"
        )
    )
    return buf.getvalue()


def test_single_version_source_and_healthz() -> None:
    assert app.version == APP_VERSION


@pytest.mark.asyncio
async def test_calendar_create_with_attendees_is_tier3_and_executes() -> None:
    tool = CalendarCreateTool()
    args = CalendarCreateArgs(
        title=f"اجتماع مراجعة خطة سند {uuid.uuid4().hex[:6]}",
        start_time="2027-01-10T09:00:00+00:00",
        end_time="2027-01-10T10:00:00+00:00",
        attendees=["partner@example.com"],
    )
    async with async_session_factory() as session:
        res = await tool.run(args, {"device_id": "web_owner", "session": session})
        await session.commit()
        assert res["status"] == "PENDING_APPROVAL"
        assert res["risk_tier"] == 3

        from app.db.models import Action

        action = await session.get(Action, res["action_id"])
        assert action is not None
        assert action.risk_tier == 3

        # يجب رفض الاعتماد بلا بصمة
        with pytest.raises(ValueError, match="biometric"):
            await hitl_engine.process_decision(
                session=session,
                device_id="web_owner",
                action_id=action.id,
                version=action.version,
                args_hash=action.args_hash,
                decision="APPROVE",
                biometric_ok=False,
            )

        with patch(
            "app.tools.calendar._create_cloud_calendar_event", new=AsyncMock(return_value=None)
        ):
            updated = await hitl_engine.process_decision(
                session=session,
                device_id="web_owner",
                action_id=action.id,
                version=action.version,
                args_hash=action.args_hash,
                decision="APPROVE",
                biometric_ok=True,
            )
            await session.commit()

        assert updated.status == "EXECUTED"
        ev_res = await session.execute(
            select(Event).where(Event.source == "calendar", Event.content == args.title)
        )
        assert ev_res.scalar_one_or_none() is not None


@pytest.mark.asyncio
async def test_gmail_send_dispatches_via_email_path() -> None:
    tool = GmailSendTool()
    args = GmailSendArgs(
        recipient="ali@example.com",
        subject="تأكيد الموعد",
        body="تم تأكيد موعدنا غداً الساعة 10.",
    )
    async with async_session_factory() as session:
        res = await tool.run(args, {"device_id": "web_owner", "session": session})
        await session.commit()

        from app.db.models import Action

        action = await session.get(Action, res["action_id"])
        assert action is not None

        with (
            patch(
                "app.api.oauth_connect.get_valid_oauth_access_token",
                new=AsyncMock(return_value=("fake-tok", "me@gmail.com")),
            ),
            patch(
                "app.api.oauth_connect.oauth_send_email",
                new=AsyncMock(return_value={"ok": True, "provider": "google", "id": "gm_1"}),
            ) as mock_send,
        ):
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
        mock_send.assert_awaited_once()
        assert mock_send.await_args is not None
        assert mock_send.await_args.kwargs["to_addr"] == "ali@example.com"


@pytest.mark.asyncio
async def test_anthropic_stream_merges_consecutive_tool_results_and_adds_cache_control() -> None:
    captured_json: dict[str, Any] = {}

    class FakeStreamResp:
        def raise_for_status(self) -> None:
            return None

        async def __aenter__(self) -> "FakeStreamResp":
            return self

        async def __aexit__(self, *exc: Any) -> None:
            return None

        async def aiter_lines(self) -> AsyncGenerator[str, None]:
            yield 'data: {"type":"message_start","message":{"usage":{"input_tokens":100,"cache_read_input_tokens":50}}}'
            yield 'data: {"type":"content_block_delta","delta":{"type":"text_delta","text":"تم"}}'
            yield 'data: {"type":"message_delta","usage":{"output_tokens":12}}'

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
        {"role": "system", "content": "أ" * 1200},
        {"role": "user", "content": "افحص البريد والتقويم"},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {"id": "tc1", "type": "function", "function": {"name": "a", "arguments": "{}"}},
                {"id": "tc2", "type": "function", "function": {"name": "b", "arguments": "{}"}},
            ],
        },
        {"role": "tool", "tool_call_id": "tc1", "content": json.dumps({"r": 1})},
        {"role": "tool", "tool_call_id": "tc2", "content": json.dumps({"r": 2})},
    ]
    tools = [
        {
            "type": "function",
            "function": {"name": "a", "description": "A", "parameters": {"type": "object"}},
        },
        {
            "type": "function",
            "function": {"name": "b", "description": "B", "parameters": {"type": "object"}},
        },
    ]

    events = [ev async for ev in client.chat_stream("reasoner", messages=messages, tools=tools)]
    done_ev = next(ev for ev in events if ev.type == "done")
    assert done_ev.response is not None
    assert done_ev.response.tokens_in == 150
    assert done_ev.response.tokens_out == 12

    # يجب دمج نتيجتي الأدوات في رسالة user واحدة
    anth_msgs = captured_json["messages"]
    assert anth_msgs[-1]["role"] == "user"
    assert isinstance(anth_msgs[-1]["content"], list)
    assert len(anth_msgs[-1]["content"]) == 2
    assert isinstance(captured_json["system"], list)
    assert captured_json["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert captured_json["tools"][-1]["cache_control"] == {"type": "ephemeral"}


@pytest.mark.asyncio
async def test_chat_stream_falls_back_from_fast_to_reasoner() -> None:
    cfg = ModelsConfig(
        profiles={
            "fast": ProfileConfig(
                chain=[ChainEntry(base_url="http://invalid.local/v1", model="fast-m", api_key="k")],
                tools=False,
                cloud=True,
            ),
            "reasoner": ProfileConfig(
                chain=[ChainEntry(base_url="http://ok.local/v1", model="reasoner-m", api_key="k")],
                tools=True,
                cloud=True,
            ),
        }
    )
    client = LLMClient(config=cfg)

    fake_fast = MagicMock()
    fake_fast.chat.completions.create = AsyncMock(side_effect=RuntimeError("fast down"))

    class _Delta:
        content = "أهلاً"
        tool_calls = None

    class _Choice:
        delta = _Delta()

    class _Chunk:
        choices = [_Choice()]
        usage = None

    async def _fake_reasoner_stream(*args: Any, **kwargs: Any) -> AsyncGenerator[_Chunk, None]:
        yield _Chunk()

    fake_reasoner = MagicMock()
    fake_reasoner.chat.completions.create = AsyncMock(return_value=_fake_reasoner_stream())

    def _pick_client(entry: ChainEntry, api_key: str) -> MagicMock:
        return fake_fast if entry.model == "fast-m" else fake_reasoner

    with patch.object(client, "_get_openai_client", side_effect=_pick_client):
        events = [
            ev async for ev in client.chat_stream("fast", [{"role": "user", "content": "هلا"}])
        ]

    assert any(ev.type == "text_delta" and ev.text == "أهلاً" for ev in events)
    done_ev = next(ev for ev in events if ev.type == "done")
    assert done_ev.response is not None
    assert done_ev.response.model_used == "reasoner-m"


def test_smart_lazy_router_narrows_focused_requests() -> None:
    d_rem = route_request("ذكرني بكره الساعة 9")
    assert d_rem.categories == {"reminders"}
    assert d_rem.profile == "reasoner"

    d_cal = route_request("وش مواعيدي هذا الأسبوع")
    assert d_cal.categories == {"calendar"}

    # التحقق من الروابط المتكاملة بين المجالات
    d_reply = route_request("رد على أحمد")
    assert {"reply", "inbox", "browser"}.issubset(d_reply.categories)

    d_wa = route_request("وش آخر رسالة في واتساب؟")
    assert {"inbox", "browser"}.issubset(d_wa.categories)


def test_ws_ticket_is_single_use() -> None:
    ticket, ttl = issue_ws_ticket("web_owner", ttl_s=30)
    assert ttl == 30
    assert consume_ws_ticket(ticket) == "web_owner"
    # يمنع إعادة استخدام التذكرة نفسها
    assert consume_ws_ticket(ticket) is None


@pytest.mark.asyncio
async def test_security_headers_and_ws_ticket_endpoint() -> None:
    token, _ = mint_jwt_access_token("web_owner")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        r = await c.get("/healthz")
        assert r.status_code == 200
        assert r.json()["version"] == APP_VERSION
        assert r.headers["x-content-type-options"] == "nosniff"
        assert r.headers["x-frame-options"] == "DENY"
        assert "default-src 'self'" in r.headers["content-security-policy"]

        tr = await c.post("/v1/auth/ws-ticket", headers={"Authorization": f"Bearer {token}"})
        assert tr.status_code == 200
        data = tr.json()
        assert data["expires_in"] == 30
        assert consume_ws_ticket(data["ticket"]) == "web_owner"


@pytest.mark.asyncio
async def test_validate_outbound_url_async_blocks_internal() -> None:
    ok_local, _ = await validate_outbound_url_async("http://127.0.0.1:8000/healthz")
    assert ok_local is False
    ok_meta, _ = await validate_outbound_url_async("http://169.254.169.254/latest/meta-data/")
    assert ok_meta is False
    ok_pub, _ = await validate_outbound_url_async("https://example.com/")
    assert ok_pub is True


@pytest.mark.asyncio
async def test_pdf_upload_extracts_text() -> None:
    from app.api.deps import get_authenticated_actor

    pdf_bytes = _make_minimal_pdf("Hello Sanad PDF 410")
    app.dependency_overrides[get_authenticated_actor] = lambda: "web_owner"
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            r = await c.post(
                "/v1/files/upload",
                files={
                    "file": (f"sample_{uuid.uuid4().hex[:6]}.pdf", pdf_bytes, "application/pdf")
                },
            )
    finally:
        app.dependency_overrides.pop(get_authenticated_actor, None)
    assert r.status_code == 201
    body = r.json()
    assert body["extracted_text"] is not None
    assert "Hello Sanad PDF 410" in body["extracted_text"]
