"""اختبارات المرحلة 1 الشاملة: البث الفوري، التوجيه الكسول للأدوات، الطابور الدائم، FTS5، وقراءة Office."""

import asyncio
import json
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from typing import Any

import pytest

from app.core.agent.loop import AgentRunner
from app.core.agent.memory import remember, search_memories
from app.core.agent.router import route_request
from app.core.llm.client import LLMClient, LLMResponse, LLMStreamEvent
from app.core.queue.manager import DurableTaskQueue
from app.core.ws.connection_manager import connection_manager
from app.db.base import async_session_factory, init_db
from app.db.models import AgentTask, Device
from app.tools.inbox import ReadDocumentArgs, ReadDocumentTool, SearchInboxArgs, SearchInboxTool
from app.tools.office.specs import DocSection, DocSpec
from app.tools.office.tool import GenerateDocumentArgs, GenerateDocumentTool
from app.tools.registry import tool_registry


def test_lazy_tool_router_reduces_tools_and_excludes_mocks() -> None:
    """التحقق من تقليص الأدوات المحملة حسب النية واستبعاد أدوات mock من الإنتاج."""
    prod_tool_names = [t.name for t in tool_registry.list_tools(include_mocks=False)]
    assert "mock_t2" not in prod_tool_names
    assert "mock_t3" not in prod_tool_names

    # 1. تحية بسيطة -> 0 أدوات + نموذج سريع + بدون بحث ذاكرة
    d_greet = route_request("مرحباً")
    assert d_greet.categories == set()
    assert d_greet.profile == "fast"
    assert d_greet.needs_memory_search is False

    # 2. استفسار عن رسائل واتساب -> نموذج رئيسي مع شمول inbox وbrowser بدون تقييد صلب بالكلمات
    d_inbox = route_request("وش آخر رسالة في واتساب؟")
    assert "inbox" in d_inbox.categories
    assert "browser" in d_inbox.categories
    assert d_inbox.profile == "reasoner"
    inbox_only = tool_registry.get_openai_tools(categories={"inbox"})
    assert len(inbox_only) == 6
    assert len(json.dumps(inbox_only, ensure_ascii=False)) < 3500

    # 3. طلب إيجاز اليوم -> يشمل فئة briefing
    d_brief = route_request("وش صار اليوم؟")
    assert "briefing" in d_brief.categories
    assert len(tool_registry.get_openai_tools(categories={"briefing"})) == 1


@pytest.mark.asyncio
async def test_streaming_agent_loop_emits_deltas_and_cost() -> None:
    """التحقق من البث اللحظي للحالة والـ deltas وحساب الـ Tokens والتكلفة."""

    class FakeStreamingLLM(LLMClient):
        async def chat_stream(  # type: ignore[override]
            self, *args: Any, **kwargs: Any
        ) -> AsyncGenerator[LLMStreamEvent, None]:
            yield LLMStreamEvent(type="text_delta", text="أهلاً ")
            yield LLMStreamEvent(type="text_delta", text="بك يا وليد!")
            yield LLMStreamEvent(
                type="done",
                response=LLMResponse(
                    text="أهلاً بك يا وليد!",
                    model_used="gpt-4o-mini",
                    profile="fast",
                    tokens_in=120,
                    tokens_out=15,
                    cost_est=0.000027,
                    latency_ms=45,
                    ttft_ms=12,
                ),
            )

    sent_frames: list[dict[str, Any]] = []

    async def fake_send_json(device_id: str, data: dict[str, Any]) -> bool:
        sent_frames.append(data)
        return True

    orig_send = connection_manager.send_json
    connection_manager.send_json = fake_send_json  # type: ignore[method-assign]
    try:
        async with async_session_factory() as session:
            await session.merge(
                Device(
                    id="dev_stream_test",
                    name="Stream Device",
                    pubkey_pem="pem",
                    created_at=datetime.now(UTC).isoformat(),
                )
            )
            await session.commit()

            runner = AgentRunner(llm_client=FakeStreamingLLM())
            reply = await runner.run(
                device_id="dev_stream_test",
                user_message="مرحباً",
                session=session,
                task_id="tsk_stream_1",
            )

        assert reply == "أهلاً بك يا وليد!"
        deltas = [f["payload"]["delta"] for f in sent_frames if f.get("type") == "assistant_delta"]
        assert deltas == ["أهلاً ", "بك يا وليد!"]

        final_msgs = [f for f in sent_frames if f.get("type") == "assistant_message"]
        assert len(final_msgs) == 1
        assert final_msgs[0]["payload"]["tokens_in"] == 120
        assert final_msgs[0]["payload"]["ttft_ms"] == 12
    finally:
        connection_manager.send_json = orig_send  # type: ignore[method-assign]


@pytest.mark.asyncio
async def test_durable_queue_idempotency_crash_recovery_and_cancel() -> None:
    """التحقق من منع التكرار، الاستئناف بعد إعادة التشغيل، والإلغاء الفوري للطابور الدائم."""
    import uuid

    run_tag = uuid.uuid4().hex[:8]
    q = DurableTaskQueue(max_concurrency=2)
    executed_ids: list[str] = []

    async def executor(task_row: AgentTask) -> dict[str, Any]:
        payload = json.loads(task_row.payload_json)
        if payload.get("sleep"):
            await asyncio.sleep(5.0)
        executed_ids.append(task_row.id)
        return {"ok": True}

    q.set_executor(executor)

    # 1. اختبار منع التكرار (Idempotency)
    idem_key = f"idem_unique_{run_tag}"
    t1, is_new_1 = await q.enqueue(
        device_id="dev_q",
        kind="chat_turn",
        payload={"user_message": "اختبار 1"},
        idempotency_key=idem_key,
    )
    t2, is_new_2 = await q.enqueue(
        device_id="dev_q",
        kind="chat_turn",
        payload={"user_message": "اختبار 1"},
        idempotency_key=idem_key,
    )
    assert is_new_1 is True
    assert is_new_2 is False
    assert t1.id == t2.id

    # 2. محاكاة سقوط الخادم وسط مهمة في حالة RUNNING ثم استئنافها
    crashed_id = f"tsk_crashed_{run_tag}"
    async with async_session_factory() as session:
        crashed = AgentTask(
            id=crashed_id,
            idempotency_key=f"idem_crashed_{run_tag}",
            device_id="dev_q",
            kind="chat_turn",
            status="RUNNING",
            payload_json=json.dumps({"user_message": "استئناف بعد إعادة التشغيل"}),
            attempt_count=1,
            max_attempts=3,
            created_at=datetime.now(UTC).isoformat(),
            started_at=datetime.now(UTC).isoformat(),
        )
        await session.merge(crashed)
        await session.commit()

    await q.start()
    try:
        # انتظار تنفيذ المهمتين (العادية + المستأنفة)
        for _ in range(30):
            row1 = await q.get_task(t1.id)
            row_c = await q.get_task(crashed_id)
            if row1 and row1.status == "COMPLETED" and row_c and row_c.status == "COMPLETED":
                break
            await asyncio.sleep(0.05)

        row1 = await q.get_task(t1.id)
        row_c = await q.get_task(crashed_id)
        assert row1 is not None and row1.status == "COMPLETED"
        assert row_c is not None and row_c.status == "COMPLETED"
        assert executed_ids.count(t1.id) == 1
        assert executed_ids.count(crashed_id) == 1

        # 3. اختبار الإلغاء الفوري بزر واحد
        t_slow, _ = await q.enqueue(
            device_id="dev_q",
            kind="chat_turn",
            payload={"user_message": "مهمة طويلة", "sleep": True},
            idempotency_key=f"idem_slow_cancel_{run_tag}",
        )
        await asyncio.sleep(0.1)
        cancelled = await q.cancel(t_slow.id, device_id="dev_q")
        assert cancelled is True
        await asyncio.sleep(0.05)
        row_slow = await q.get_task(t_slow.id)
        assert row_slow is not None and row_slow.status == "CANCELLED"
    finally:
        await q.stop()


@pytest.mark.asyncio
async def test_fts5_quote_and_special_chars_do_not_crash() -> None:
    """التحقق من عدم انهيار FTS5 عند احتواء الرسالة على علامات اقتباس أو رموز خاصة."""
    async with async_session_factory() as session:
        await remember(category="fact", content="مشروع سند يعمل بكفاءة عالية", session=session)
        await session.commit()

        res = await search_memories('ما حالة "مشروع سند" (الآن)*^؟', session=session)
        assert len(res) >= 1

    inbox_tool = SearchInboxTool()
    res_inbox = await inbox_tool.run(SearchInboxArgs(query='بحث "مهم" (جداً)*'), ctx={})
    assert "results" in res_inbox


@pytest.mark.asyncio
async def test_read_document_extracts_real_docx_text() -> None:
    """التحقق من استخراج النص العربي الحقيقي من ملف .docx بدلاً من رموز ZIP التالفة."""
    async with async_session_factory() as session:
        gen_tool = GenerateDocumentTool()
        spec = DocSpec(
            title="خطة الربع الأول",
            sections=[
                DocSection(
                    heading="الأهداف الرئيسية",
                    paragraphs=["إطلاق النسخة الثانية من مساعد سند الشخصي."],
                )
            ],
        )
        gen_res = await gen_tool.run(
            GenerateDocumentArgs(kind="docx", spec=spec.model_dump()),
            ctx={"session": session},
        )
        await session.commit()

    read_tool = ReadDocumentTool()
    read_res = await read_tool.run(ReadDocumentArgs(file_id=gen_res["file_id"]), ctx={})
    assert "error" not in read_res
    assert "خطة الربع الأول" in read_res["content"]
    assert "إطلاق النسخة الثانية من مساعد سند الشخصي" in read_res["content"]


@pytest.mark.asyncio
async def test_init_db_is_idempotent() -> None:
    """التحقق من أن init_db() تهيئ الجداول وFTS5 بنجاح وإعادة استدعائها آمن."""
    await init_db()
    await init_db()
