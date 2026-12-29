"""حلقة الوكيل الذكي الداعمة للبث الفوري (Streaming Agent Loop) والتوجيه الذكي للأدوات (R-18)."""

import asyncio
import json
import time
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.agent.context import assemble_agent_context
from app.core.agent.policy import AgentSessionState, policy
from app.core.agent.router import route_request
from app.core.hitl.engine import hitl_engine
from app.core.llm.client import LLMClient, LLMResponse
from app.core.safety.kill_switch import is_kill_switch_active
from app.core.ws.connection_manager import connection_manager
from app.core.ws.protocol import make_envelope
from app.db.models import ChatMessage
from app.tools.registry import tool_registry


class AgentRunner:
    """منفذ حلقة التفكير مع بث لحظي للحالة والنص وحساب الـ Tokens والتكلفة لكل مهمة."""

    def __init__(self, llm_client: LLMClient | None = None) -> None:
        self.llm = llm_client or LLMClient()

    def _resolve_profile(self, preferred: str) -> str:
        """اختيار البروفايل المطلوب مع التراجع الآمن لـ reasoner إن لم يكن fast مهيئاً فعلياً."""
        if isinstance(self.llm, LLMClient):
            prof = self.llm.config.profiles.get(preferred)
            if prof and prof.enabled and prof.chain:
                # لا نستخدم fast إذا كان يحتوي فقط على القالب الافتراضي غير المهيأ (auto/best-fast)
                if preferred == "fast" and all(
                    e.model in ("auto/best-fast", "auto/best-chat", "deepseek-flash")
                    for e in prof.chain
                ):
                    return "reasoner"
                return preferred
        return "reasoner"

    async def _emit_status(
        self,
        device_id: str,
        task_id: str,
        stage: str,
        step: int = 0,
        tool_name: str | None = None,
    ) -> None:
        payload: dict[str, Any] = {
            "task_id": task_id,
            "stage": stage,
            "step": step,
        }
        if tool_name:
            payload["tool"] = tool_name
        await connection_manager.send_json(device_id, make_envelope("agent_status", payload))

    async def run(
        self,
        device_id: str,
        user_message: str,
        session: AsyncSession,
        history_messages: list[dict[str, str]] | None = None,
        trigger_event_id: str | None = None,
        task_id: str | None = None,
        has_attachments: bool = False,
        image_attachments: list[dict[str, str]] | None = None,
        sensitivity_max: str = "normal",
        conversation_id: str | None = None,
        on_token: Callable[[str], Awaitable[None]] | None = None,
        on_stage: Callable[[str, str | None], Awaitable[None]] | None = None,
        on_usage: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
    ) -> str:
        """تشغيل دورة الوكيل الكاملة مع البث اللحظي والالتزام بالحدود القصوى R-18 و R-17."""
        if await is_kill_switch_active(session):
            killed_msg = (
                "الوكيل متوقف حالياً عبر زر الإيقاف الطارئ. أعد تفعيله من الإعدادات للمتابعة."
            )
            await connection_manager.send_json(
                device_id,
                make_envelope("error", {"code": "KILL_SWITCH_ACTIVE", "message": killed_msg}),
            )
            return killed_msg

        effective_task_id = task_id or f"tsk_{uuid.uuid4().hex[:12]}"
        initial_tainted = bool(trigger_event_id or has_attachments)
        agent_session = AgentSessionState(device_id=device_id, tainted=initial_tainted)
        t0 = time.perf_counter()

        routing = route_request(
            user_message=user_message,
            has_attachments=has_attachments,
            trigger_event_id=trigger_event_id,
        )
        profile_name = self._resolve_profile(routing.profile)

        # 1. بناء السياق بدقة دون استعلامات ذاكرة زائدة للتحيات
        messages = await assemble_agent_context(
            user_query=user_message,
            device_id=device_id,
            session=session,
            trigger_event_id=trigger_event_id,
            needs_memory_search=routing.needs_memory_search,
            extra_history=history_messages,
            conversation_id=None if trigger_event_id else conversation_id,
        )

        # دعم الوسائط المتعددة (Vision) للمرفقات الصورية العادية فقط (R-08)
        if image_attachments and sensitivity_max == "normal" and messages:
            content_blocks: list[dict[str, Any]] = [{"type": "text", "text": user_message}]
            for img in image_attachments[:3]:
                mime = str(img.get("mime") or "image/png")
                b64 = str(img.get("base64") or "")
                if mime.startswith("image/") and b64:
                    content_blocks.append(
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{mime};base64,{b64}"},
                        }
                    )
            if len(content_blocks) > 1 and messages[-1].get("role") == "user":
                messages[-1]["content"] = content_blocks

        from app.core.agent.conversations import ensure_conversation, touch_conversation

        conv_id = await ensure_conversation(
            session, conversation_id, user_message, system_initiated=bool(trigger_event_id)
        )

        # حفظ رسالة المستخدم بمعرف UUID فريد (بلا تصادم ميلي ثانية)
        user_chat = ChatMessage(
            id=f"msg_{uuid.uuid4().hex[:16]}",
            role="user",
            source="text",
            content=user_message,
            created_at=datetime.now(UTC).isoformat(),
            conversation_id=conv_id,
        )
        session.add(user_chat)
        await session.commit()

        total_tokens_in = 0
        total_tokens_out = 0
        total_cost_est = 0.0
        first_ttft_ms = 0
        last_model = ""

        await self._emit_status(device_id, effective_task_id, stage="thinking", step=1)
        if on_stage:
            await on_stage("thinking", None)

        # 2. حلقة الاستدعاء والتفكير مع القيود R-18 والبث الفوري
        while (
            agent_session.steps < 8
            and agent_session.tool_calls_count < 12
            and (time.perf_counter() - t0) < 90
        ):
            agent_session.steps += 1
            visible_tools = policy.visible_tools(agent_session, categories=routing.categories)

            resp: LLMResponse | None = None
            if isinstance(self.llm, LLMClient):
                async for ev in self.llm.chat_stream(
                    profile=profile_name,
                    messages=messages,
                    tools=visible_tools if visible_tools else None,
                    sensitivity_max=sensitivity_max,
                    session=session,
                ):
                    if ev.type == "text_delta" and ev.text:
                        if on_token:
                            await on_token(ev.text)
                        await connection_manager.send_json(
                            device_id,
                            make_envelope(
                                "assistant_delta",
                                {"task_id": effective_task_id, "delta": ev.text},
                            ),
                        )
                    elif ev.type == "done" and ev.response is not None:
                        resp = ev.response
                if resp is None:
                    raise RuntimeError("LLM stream ended without final response")
            else:
                # مسار التوافق مع الاختبارات التي تحاكي self.llm.chat عبر AsyncMock
                resp = await self.llm.chat(
                    profile=profile_name,
                    messages=messages,
                    tools=visible_tools if visible_tools else None,
                    sensitivity_max=sensitivity_max,
                    session=session,
                )

            total_tokens_in += resp.tokens_in
            total_tokens_out += resp.tokens_out
            total_cost_est += resp.cost_est
            last_model = resp.model_used
            if first_ttft_ms == 0 and resp.ttft_ms > 0:
                first_ttft_ms = resp.ttft_ms

            if resp.tool_calls:
                messages.append(
                    {
                        "role": "assistant",
                        "content": resp.text,
                        "tool_calls": [
                            {
                                "id": tc.id,
                                "type": "function",
                                "function": {"name": tc.name, "arguments": tc.arguments},
                            }
                            for tc in resp.tool_calls
                        ],
                    }
                )

                self_hitl_tools = {
                    "propose_reply",
                    "schedule_message",
                    "gmail_send",
                    "calendar_create",
                    "email_send",
                    "whatsapp_send_message",
                    "browser_send_message",
                    "linkedin_apply_assist",
                    "mcp_invoke_tool",
                }

                # التحقق المسبق من كل أداة في الدفعة لتقرير إمكانية التنفيذ المتوازي الآمن لأدوات القراءة (Tier 0)
                prepared: list[
                    tuple[
                        Any,
                        Any | None,
                        Any | None,
                        dict[str, Any] | None,
                        Any | None,
                        dict[str, Any] | None,
                    ]
                ] = []
                for tc in resp.tool_calls:
                    tool = tool_registry.get(tc.name)
                    if not tool:
                        prepared.append(
                            (tc, None, None, None, None, {"error": f"Tool '{tc.name}' not found"})
                        )
                        continue
                    try:
                        args_data = json.loads(tc.arguments)
                        validated_args = tool.args_model.model_validate(args_data)
                    except Exception as parse_err:
                        prepared.append(
                            (
                                tc,
                                None,
                                None,
                                None,
                                None,
                                {"error": f"Invalid arguments: {parse_err}"},
                            )
                        )
                        continue
                    auth_decision = policy.authorize(tool, args_data, agent_session)
                    if not auth_decision.allowed:
                        prepared.append((tc, None, None, None, None, auth_decision.as_tool_error()))
                        continue
                    agent_session.tool_calls_count += 1
                    prepared.append((tc, tool, validated_args, args_data, auth_decision, None))

                valid_items: list[tuple[Any, Any, Any, dict[str, Any], Any]] = [
                    (p[0], p[1], p[2], p[3], p[4])
                    for p in prepared
                    if p[1] is not None and p[3] is not None and p[4] is not None and p[5] is None
                ]
                can_run_parallel = len(valid_items) > 1 and all(
                    max(v_tool.risk_tier, v_auth.elevated_tier or 0) == 0
                    and v_tool.name not in self_hitl_tools
                    for _, v_tool, _, _, v_auth in valid_items
                )

                if can_run_parallel:
                    for _, v_tool, _, _, _ in valid_items:
                        await self._emit_status(
                            device_id,
                            effective_task_id,
                            stage="tool_call",
                            step=agent_session.steps,
                            tool_name=v_tool.name,
                        )
                        if on_stage:
                            await on_stage("tool_call", v_tool.name)

                    async def _exec_t0(t: Any, vargs: Any) -> dict[str, Any]:
                        res: dict[str, Any] = await t.run(
                            vargs, ctx={"device_id": device_id, "session": session}
                        )
                        return res

                    parallel_results = await asyncio.gather(
                        *[_exec_t0(v_tool, v_args) for _, v_tool, v_args, _, _ in valid_items]
                    )
                    res_iter = iter(parallel_results)
                    for tc, p_tool, _, _, _, err_payload in prepared:
                        if err_payload is not None:
                            messages.append(
                                {
                                    "role": "tool",
                                    "tool_call_id": tc.id,
                                    "content": json.dumps(err_payload, ensure_ascii=False),
                                }
                            )
                            continue
                        assert p_tool is not None
                        tool_result_content = next(res_iter)
                        if p_tool.returns_untrusted:
                            agent_session.tainted = True
                        await self._emit_status(
                            device_id,
                            effective_task_id,
                            stage="tool_done",
                            step=agent_session.steps,
                            tool_name=p_tool.name,
                        )
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": tc.id,
                                "content": json.dumps(tool_result_content, ensure_ascii=False),
                            }
                        )
                else:
                    for tc, p_tool, p_vargs, p_args, p_auth, err_payload in prepared:
                        if err_payload is not None:
                            messages.append(
                                {
                                    "role": "tool",
                                    "tool_call_id": tc.id,
                                    "content": json.dumps(err_payload, ensure_ascii=False),
                                }
                            )
                            continue

                        assert p_tool is not None and p_args is not None and p_auth is not None
                        await self._emit_status(
                            device_id,
                            effective_task_id,
                            stage="tool_call",
                            step=agent_session.steps,
                            tool_name=p_tool.name,
                        )
                        if on_stage:
                            await on_stage("tool_call", p_tool.name)

                        effective_tier = max(p_tool.risk_tier, p_auth.elevated_tier or 0)
                        if p_tool.name in self_hitl_tools:
                            tool_result_content = await p_tool.run(
                                p_vargs,
                                ctx={
                                    "device_id": device_id,
                                    "session": session,
                                    "tainted": agent_session.tainted,
                                    "conversation_id": conv_id,
                                    "elevated_tier": effective_tier,
                                },
                            )
                            if p_tool.name == "propose_reply" and tool_result_content.get(
                                "action_id"
                            ):
                                agent_session.reply_proposals_count += 1
                        elif effective_tier >= 2:
                            action = await hitl_engine.create_action(
                                session=session,
                                device_id=device_id,
                                tool=p_tool,
                                args_dict=p_args,
                                session_tainted=agent_session.tainted,
                                extra_warnings=([p_auth.warning] if p_auth.warning else None),
                                risk_tier_override=effective_tier,
                                conversation_id=conv_id,
                            )
                            if p_tool.name in ("mock_t2", "propose_reply"):
                                agent_session.reply_proposals_count += 1

                            tool_result_content = {
                                "status": "pending_user_approval",
                                "action_id": action.id,
                                "notice": "تم تجهيز بطاقة الموافقة وإرسالها للمستخدم للاعتماد.",
                            }
                        else:
                            tool_result_content = await p_tool.run(
                                p_vargs,
                                ctx={"device_id": device_id, "session": session},
                            )

                        if p_tool.returns_untrusted:
                            agent_session.tainted = True

                        await self._emit_status(
                            device_id,
                            effective_task_id,
                            stage="tool_done",
                            step=agent_session.steps,
                            tool_name=p_tool.name,
                        )

                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": tc.id,
                                "content": json.dumps(tool_result_content, ensure_ascii=False),
                            }
                        )
            else:
                final_text = resp.text.strip()
                msg_id = f"msg_{uuid.uuid4().hex[:16]}"
                total_latency_ms = int((time.perf_counter() - t0) * 1000)

                assistant_chat = ChatMessage(
                    id=msg_id,
                    role="assistant",
                    source="text",
                    content=final_text,
                    created_at=datetime.now(UTC).isoformat(),
                    conversation_id=conv_id,
                )
                session.add(assistant_chat)
                await touch_conversation(session, conv_id)

                await connection_manager.enqueue_and_send(
                    session=session,
                    device_id=device_id,
                    msg_type="assistant_message",
                    payload={
                        "task_id": effective_task_id,
                        "conversation_id": conv_id,
                        "message_id": msg_id,
                        "text": final_text,
                        "tts_ok": True,
                        "model": last_model,
                        "tokens_in": total_tokens_in,
                        "tokens_out": total_tokens_out,
                        "cost_est": round(total_cost_est, 6),
                        "ttft_ms": first_ttft_ms,
                        "latency_ms": total_latency_ms,
                    },
                )
                if on_usage:
                    await on_usage(
                        {
                            "model": last_model,
                            "tokens_in": total_tokens_in,
                            "tokens_out": total_tokens_out,
                            "cost_est": round(total_cost_est, 6),
                            "ttft_ms": first_ttft_ms,
                            "latency_ms": total_latency_ms,
                        }
                    )
                await self._emit_status(
                    device_id, effective_task_id, stage="done", step=agent_session.steps
                )
                return final_text

        # إرسال رسالة الاعتذار الأمنية للعميل عند بلوغ الحد الأقصى (عدم تعليق العميل أبداً)
        fallback_msg = "اعتذر، استغرقت العملية خطوات أكثر من الحد المسموح به لأسباب أمنية."
        msg_id = f"msg_{uuid.uuid4().hex[:16]}"
        session.add(
            ChatMessage(
                id=msg_id,
                role="assistant",
                source="text",
                content=fallback_msg,
                created_at=datetime.now(UTC).isoformat(),
                conversation_id=conv_id,
            )
        )
        await connection_manager.enqueue_and_send(
            session=session,
            device_id=device_id,
            msg_type="assistant_message",
            payload={
                "task_id": effective_task_id,
                "conversation_id": conv_id,
                "message_id": msg_id,
                "text": fallback_msg,
                "tts_ok": True,
                "limit_reached": True,
            },
        )
        return fallback_msg

    async def execute_queued_task(self, task_row: Any) -> dict[str, Any]:
        """منفّذ المهام المسجل في DurableTaskQueue."""
        payload = json.loads(task_row.payload_json) if task_row.payload_json else {}
        t0 = time.perf_counter()
        async with async_session_factory_helper() as session:
            try:
                reply = await self.run(
                    device_id=task_row.device_id,
                    user_message=payload.get("user_message", ""),
                    session=session,
                    trigger_event_id=payload.get("trigger_event_id"),
                    task_id=task_row.id,
                    has_attachments=bool(payload.get("has_attachments", False)),
                    sensitivity_max=payload.get("sensitivity_max", "normal"),
                    conversation_id=payload.get("conversation_id"),
                )
                return {
                    "reply": reply,
                    "latency_ms": int((time.perf_counter() - t0) * 1000),
                }
            except asyncio.CancelledError:
                raise


def async_session_factory_helper() -> Any:
    """استيراد كسول لـ async_session_factory لتسهيل الاختبارات."""
    from app.db.base import async_session_factory

    return async_session_factory()


agent_runner = AgentRunner()
