"""عميل الذكاء الاصطناعي المحايد والداعم للبث الفوري (Streaming) وتجمع الاتصالات.

يدعم: OpenAI / OpenAI-Compatible (OmniRoute, Gemini Compat, Ollama) وAnthropic Messages API.
يفرض بوابات الأمان R-08 و R-19 وميزانية R-18 وحساب التكلفة لكل طلب.
"""

import json
import os
import time
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import httpx
from openai import AsyncOpenAI
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.llm.budget import check_budget_available
from app.core.llm.cli_providers import (
    CLI_PROVIDER_IDS,
    resolve_cli_provider,
    stream_cli_provider,
    test_cli_provider,
)
from app.core.llm.profiles import ChainEntry, ModelsConfig, load_models_config
from app.core.safety.logging_filter import logger
from app.db.models import LLMUsage

# جدول تسعير افتراضي ($ لكل مليون توكن: إدخال، إخراج) في حال عدم تحديده في الإعدادات
DEFAULT_MODEL_PRICING: dict[str, tuple[float, float]] = {
    "gpt-5": (1.25, 10.00),
    "gpt-4.1-nano": (0.10, 0.40),
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-4.1": (2.00, 8.00),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "o4-mini": (1.10, 4.40),
    "o3-mini": (1.10, 4.40),
    "claude-sonnet-4-5": (3.00, 15.00),
    "claude-opus-4-5": (5.00, 25.00),
    "claude-haiku-4-5": (1.00, 5.00),
    "claude-sonnet-4": (3.00, 15.00),
    "claude-opus-4": (15.00, 75.00),
    "claude-3-5-sonnet": (3.00, 15.00),
    "claude-3-5-haiku": (0.80, 4.00),
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-2.5-pro": (1.25, 10.00),
    "deepseek-v3": (0.27, 1.10),
    "deepseek-r1": (0.55, 2.19),
    "deepseek-chat": (0.27, 1.10),
    "deepseek-reasoner": (0.55, 2.19),
    "grok-3-mini": (0.30, 0.50),
    "grok-3": (3.00, 15.00),
    "mistral-large": (2.00, 6.00),
    "qwen-plus": (0.40, 1.20),
    "qwen-max": (1.60, 6.40),
}


def estimate_cost_usd(
    model: str,
    tokens_in: int,
    tokens_out: int,
    entry: ChainEntry | None = None,
) -> float:
    """تقدير تكلفة الاستدعاء بالدولار الأمريكي."""
    if entry and (
        entry.provider == "ollama"
        or entry.provider in CLI_PROVIDER_IDS
        or entry.base_url.startswith("cli://")
    ):
        return 0.0
    in_rate = entry.cost_per_1m_in if entry and entry.cost_per_1m_in is not None else None
    out_rate = entry.cost_per_1m_out if entry and entry.cost_per_1m_out is not None else None

    if in_rate is None or out_rate is None:
        m_low = model.lower()
        for prefix, (p_in, p_out) in DEFAULT_MODEL_PRICING.items():
            if prefix in m_low:
                in_rate = p_in if in_rate is None else in_rate
                out_rate = p_out if out_rate is None else out_rate
                break
        if in_rate is None:
            in_rate = 0.0
        if out_rate is None:
            out_rate = 0.0

    return round((tokens_in * in_rate + tokens_out * out_rate) / 1_000_000.0, 6)


class SecurityPolicyViolationError(Exception):
    """خطأ انتهاك السياسة الأمنية (مثل إرسال بيانات حساسة لسحابة LLM)."""

    pass


class LLMToolCall(BaseModel):
    id: str
    name: str
    arguments: str


class LLMResponse(BaseModel):
    text: str
    tool_calls: list[LLMToolCall] = []
    model_used: str
    profile: str
    tokens_in: int = 0
    tokens_out: int = 0
    cost_est: float = 0.0
    latency_ms: int = 0
    ttft_ms: int = 0


class LLMStreamEvent(BaseModel):
    """حدث بث فوري من طبقة النماذج."""

    type: Literal["text_delta", "done"]
    text: str = ""
    response: LLMResponse | None = None


class LLMClient:
    """العميل الموحد للنماذج الذكية مع تجمع اتصالات دائم وبث فوري وسلسلة بدائل."""

    def __init__(self, config: ModelsConfig | None = None) -> None:
        self.config = config or load_models_config()
        self._openai_clients: dict[tuple[str, str, int], AsyncOpenAI] = {}
        self._http_client: httpx.AsyncClient | None = None

    def _get_http_client(self) -> httpx.AsyncClient:
        if self._http_client is None or self._http_client.is_closed:
            self._http_client = httpx.AsyncClient(
                limits=httpx.Limits(max_connections=30, max_keepalive_connections=15),
                timeout=httpx.Timeout(60.0, connect=10.0),
            )
        return self._http_client

    def _get_openai_client(self, entry: ChainEntry, api_key: str) -> AsyncOpenAI:
        cache_key = (entry.base_url.rstrip("/"), api_key, entry.timeout_s)
        client = self._openai_clients.get(cache_key)
        if client is None:
            client = AsyncOpenAI(
                base_url=entry.base_url.rstrip("/"),
                api_key=api_key,
                timeout=float(entry.timeout_s),
            )
            self._openai_clients[cache_key] = client
        return client

    async def aclose(self) -> None:
        """إغلاق تجمع الاتصالات بنظافة عند إيقاف الخادم."""
        for client in self._openai_clients.values():
            await client.close()
        self._openai_clients.clear()
        if self._http_client and not self._http_client.is_closed:
            await self._http_client.aclose()
            self._http_client = None

    def get_api_key(self, entry: ChainEntry) -> str:
        """استخراج مفتاح API من الإدخال المباشر أو أسرار Docker أو متغيرات البيئة."""
        if entry.api_key:
            return entry.api_key.strip()
        if not entry.api_key_env:
            return "no-key-required"

        secret_path = Path(f"/run/secrets/{entry.api_key_env.lower()}")
        if secret_path.is_file():
            val = secret_path.read_text(encoding="utf-8").strip()
            if val:
                return val

        env_val = os.environ.get(entry.api_key_env, "").strip()
        if env_val:
            return env_val

        if (
            entry.provider == "ollama"
            or entry.provider in CLI_PROVIDER_IDS
            or entry.base_url.startswith("cli://")
            or "localhost" in entry.base_url
            or "127.0.0.1" in entry.base_url
            or "host.docker.internal" in entry.base_url
            or "192.168." in entry.base_url
        ):
            return "local-no-key"

        return "dummy-key"

    def _check_entry_policies(
        self,
        profile: str,
        profile_cloud: bool,
        entry: ChainEntry,
        sensitivity_max: str,
    ) -> bool:
        """التحقق من بوابات R-08 و R-19. يعيد False إذا يجب تخطي المدخل."""
        if (
            sensitivity_max in ("sensitive", "secret")
            and profile_cloud
            and not self.config.policy.allow_cloud_for_sensitive
        ):
            raise SecurityPolicyViolationError("R-08: Cloud LLM forbidden for sensitive content")

        if self.config.policy.forbid_free_tier and entry.tier.lower() == "free":
            logger.warning(
                "skipping_free_tier_entry_by_r19",
                profile=profile,
                model=entry.model,
            )
            return False
        return True

    async def _record_usage(
        self,
        session: AsyncSession | None,
        profile: str,
        model: str,
        tokens_in: int,
        tokens_out: int,
        cost_est: float,
        latency_ms: int,
        sensitivity_max: str,
        ok: int,
        error: str | None = None,
    ) -> None:
        if not session:
            return
        usage_entry = LLMUsage(
            ts=datetime.now(UTC).isoformat(),
            purpose=profile,
            profile=profile,
            model=model,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cost_est=cost_est,
            latency_ms=latency_ms,
            sensitivity_max=sensitivity_max,
            ok=ok,
            error=error[:255] if error else None,
        )
        session.add(usage_entry)
        await session.commit()

    async def chat_stream(
        self,
        profile: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        response_format: dict[str, Any] | None = None,
        sensitivity_max: str = "normal",
        session: AsyncSession | None = None,
    ) -> AsyncGenerator[LLMStreamEvent, None]:
        """بث رد النموذج فوراً (Token-by-Token) مع دعم سلسلة البدائل وقياس TTFT والتكلفة."""
        if profile not in self.config.profiles:
            raise ValueError(f"Unknown LLM profile: {profile}")

        profile_config = self.config.profiles[profile]
        if not profile_config.chain:
            raise ValueError(f"Profile {profile} has no configured chain entries")

        if session:
            budget_ok, _ = await check_budget_available(
                session, self.config.policy.daily_token_budget
            )
            if not budget_ok:
                raise ValueError("Daily LLM token budget exceeded (R-18)")

        errors: list[str] = []
        yielded_any = False

        for entry in profile_config.chain:
            if not self._check_entry_policies(
                profile, profile_config.cloud, entry, sensitivity_max
            ):
                continue

            api_key = self.get_api_key(entry)
            t0 = time.perf_counter()

            try:
                cli_prov = resolve_cli_provider(entry.provider, entry.base_url)
                if cli_prov is not None:
                    cli_parts: list[str] = []
                    cli_ttft = 0
                    async for delta in stream_cli_provider(
                        provider=cli_prov,
                        model=entry.model,
                        messages=messages,
                        timeout_s=max(entry.timeout_s, 90),
                    ):
                        if cli_ttft == 0:
                            cli_ttft = int((time.perf_counter() - t0) * 1000)
                        cli_parts.append(delta)
                        yielded_any = True
                        yield LLMStreamEvent(type="text_delta", text=delta)
                    cli_latency = int((time.perf_counter() - t0) * 1000)
                    full_cli_text = "".join(cli_parts)
                    await self._record_usage(
                        session=session,
                        profile=profile,
                        model=f"{cli_prov}:{entry.model}",
                        tokens_in=0,
                        tokens_out=0,
                        cost_est=0.0,
                        latency_ms=cli_latency,
                        sensitivity_max=sensitivity_max,
                        ok=1,
                    )
                    yield LLMStreamEvent(
                        type="done",
                        response=LLMResponse(
                            text=full_cli_text,
                            tool_calls=[],
                            model_used=f"{cli_prov}:{entry.model}",
                            profile=profile,
                            tokens_in=0,
                            tokens_out=0,
                            cost_est=0.0,
                            latency_ms=cli_latency,
                            ttft_ms=cli_ttft or cli_latency,
                        ),
                    )
                    return

                if entry.provider == "anthropic":
                    async for ev in self._stream_anthropic(
                        entry=entry,
                        api_key=api_key,
                        profile=profile,
                        messages=messages,
                        tools=tools if (tools and profile_config.tools) else None,
                        sensitivity_max=sensitivity_max,
                        session=session,
                        t0=t0,
                    ):
                        if ev.type == "text_delta" and ev.text:
                            yielded_any = True
                        yield ev
                    return

                client = self._get_openai_client(entry, api_key)
                kwargs: dict[str, Any] = {
                    "model": entry.model,
                    "messages": messages,
                    "stream": True,
                    "stream_options": {"include_usage": True},
                }
                if tools and profile_config.tools:
                    kwargs["tools"] = tools
                if response_format:
                    kwargs["response_format"] = response_format

                stream = await client.chat.completions.create(**kwargs)

                full_text_parts: list[str] = []
                tc_map: dict[int, dict[str, str]] = {}
                tokens_in = 0
                tokens_out = 0
                ttft_ms = 0

                async for chunk in stream:
                    if getattr(chunk, "usage", None):
                        tokens_in = chunk.usage.prompt_tokens or tokens_in
                        tokens_out = chunk.usage.completion_tokens or tokens_out

                    if not chunk.choices:
                        continue
                    delta = chunk.choices[0].delta
                    if not delta:
                        continue

                    if delta.content:
                        if ttft_ms == 0:
                            ttft_ms = int((time.perf_counter() - t0) * 1000)
                        full_text_parts.append(delta.content)
                        yielded_any = True
                        yield LLMStreamEvent(type="text_delta", text=delta.content)

                    if delta.tool_calls:
                        if ttft_ms == 0:
                            ttft_ms = int((time.perf_counter() - t0) * 1000)
                        for tc_delta in delta.tool_calls:
                            idx = tc_delta.index
                            if idx not in tc_map:
                                tc_map[idx] = {
                                    "id": tc_delta.id or f"call_{idx}",
                                    "name": "",
                                    "arguments": "",
                                }
                            if tc_delta.id:
                                tc_map[idx]["id"] = tc_delta.id
                            if tc_delta.function:
                                if tc_delta.function.name:
                                    tc_map[idx]["name"] += tc_delta.function.name
                                if tc_delta.function.arguments:
                                    tc_map[idx]["arguments"] += tc_delta.function.arguments

                latency_ms = int((time.perf_counter() - t0) * 1000)
                if ttft_ms == 0:
                    ttft_ms = latency_ms

                tool_calls = [
                    LLMToolCall(
                        id=tc_map[i]["id"],
                        name=tc_map[i]["name"],
                        arguments=tc_map[i]["arguments"],
                    )
                    for i in sorted(tc_map.keys())
                ]
                cost_est = estimate_cost_usd(entry.model, tokens_in, tokens_out, entry)

                await self._record_usage(
                    session=session,
                    profile=profile,
                    model=entry.model,
                    tokens_in=tokens_in,
                    tokens_out=tokens_out,
                    cost_est=cost_est,
                    latency_ms=latency_ms,
                    sensitivity_max=sensitivity_max,
                    ok=1,
                )

                yield LLMStreamEvent(
                    type="done",
                    response=LLMResponse(
                        text="".join(full_text_parts),
                        tool_calls=tool_calls,
                        model_used=entry.model,
                        profile=profile,
                        tokens_in=tokens_in,
                        tokens_out=tokens_out,
                        cost_est=cost_est,
                        latency_ms=latency_ms,
                        ttft_ms=ttft_ms,
                    ),
                )
                return

            except SecurityPolicyViolationError:
                raise
            except Exception as e:
                latency_ms = int((time.perf_counter() - t0) * 1000)
                err_msg = f"{type(e).__name__}: {e}"
                errors.append(f"Entry {entry.model} failed: {err_msg}")
                logger.error(
                    "llm_stream_entry_failed",
                    profile=profile,
                    model=entry.model,
                    error=err_msg,
                )
                await self._record_usage(
                    session=session,
                    profile=profile,
                    model=entry.model,
                    tokens_in=0,
                    tokens_out=0,
                    cost_est=0.0,
                    latency_ms=latency_ms,
                    sensitivity_max=sensitivity_max,
                    ok=0,
                    error=err_msg,
                )

        # إذا فشل البروفايل السريع (fast) قبل بث أي نص، نتراجع تلقائياً إلى البروفايل الرئيسي (reasoner)
        if profile == "fast" and not yielded_any and "reasoner" in self.config.profiles:
            reasoner_prof = self.config.profiles.get("reasoner")
            if reasoner_prof and reasoner_prof.enabled and reasoner_prof.chain:
                async for ev in self.chat_stream(
                    profile="reasoner",
                    messages=messages,
                    tools=tools,
                    response_format=response_format,
                    sensitivity_max=sensitivity_max,
                    session=session,
                ):
                    yield ev
                return

        raise RuntimeError(
            f"All LLM chain entries failed for profile '{profile}': {'; '.join(errors)}"
        )

    async def _stream_anthropic(
        self,
        entry: ChainEntry,
        api_key: str,
        profile: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
        sensitivity_max: str,
        session: AsyncSession | None,
        t0: float,
    ) -> AsyncGenerator[LLMStreamEvent, None]:
        """محول Anthropic Messages API الأصلي مع البث الفوري SSE."""
        system_parts: list[str] = []
        anth_messages: list[dict[str, Any]] = []
        for m in messages:
            role = m.get("role", "user")
            content = m.get("content") or ""
            if role == "system":
                system_parts.append(str(content))
            elif role == "tool":
                result_block = {
                    "type": "tool_result",
                    "tool_use_id": m.get("tool_call_id", ""),
                    "content": str(content),
                }
                # Anthropic API يرفض رسالتي user متتاليتين: ندمج tool_result المتتالية في رسالة واحدة
                if (
                    anth_messages
                    and anth_messages[-1]["role"] == "user"
                    and isinstance(anth_messages[-1]["content"], list)
                ):
                    anth_messages[-1]["content"].append(result_block)
                else:
                    anth_messages.append({"role": "user", "content": [result_block]})
            elif role == "assistant" and m.get("tool_calls"):
                blocks: list[dict[str, Any]] = []
                if content:
                    blocks.append({"type": "text", "text": str(content)})
                for tc in m["tool_calls"]:
                    fn = tc.get("function", {})
                    try:
                        parsed_input = json.loads(fn.get("arguments", "{}"))
                    except Exception:
                        parsed_input = {}
                    blocks.append(
                        {
                            "type": "tool_use",
                            "id": tc.get("id", ""),
                            "name": fn.get("name", ""),
                            "input": parsed_input,
                        }
                    )
                anth_messages.append({"role": "assistant", "content": blocks})
            elif role == "user" and isinstance(content, list):
                anth_blocks: list[dict[str, Any]] = []
                for blk in content:
                    if not isinstance(blk, dict):
                        continue
                    btype = blk.get("type")
                    if btype == "text":
                        anth_blocks.append({"type": "text", "text": str(blk.get("text", ""))})
                    elif btype == "image_url":
                        raw_url = str((blk.get("image_url") or {}).get("url") or "")
                        if raw_url.startswith("data:") and ";base64," in raw_url:
                            header_part, b64_data = raw_url.split(";base64,", 1)
                            media_type = header_part.removeprefix("data:") or "image/png"
                            anth_blocks.append(
                                {
                                    "type": "image",
                                    "source": {
                                        "type": "base64",
                                        "media_type": media_type,
                                        "data": b64_data,
                                    },
                                }
                            )
                if anth_blocks:
                    anth_messages.append({"role": "user", "content": anth_blocks})
            else:
                anth_messages.append({"role": role, "content": str(content)})

        body: dict[str, Any] = {
            "model": entry.model,
            "max_tokens": 4096,
            "messages": anth_messages,
            "stream": True,
        }
        if system_parts:
            system_text = "\n\n".join(system_parts)
            if len(system_text) >= 1024:
                body["system"] = [
                    {
                        "type": "text",
                        "text": system_text,
                        "cache_control": {"type": "ephemeral"},
                    }
                ]
            else:
                body["system"] = system_text
        if tools:
            anth_tools = [
                {
                    "name": t["function"]["name"],
                    "description": t["function"].get("description", ""),
                    "input_schema": t["function"].get("parameters", {"type": "object"}),
                }
                for t in tools
            ]
            if anth_tools:
                anth_tools[-1]["cache_control"] = {"type": "ephemeral"}
            body["tools"] = anth_tools

        base = entry.base_url.rstrip("/")
        url = f"{base}/messages" if base.endswith("/v1") else f"{base}/v1/messages"
        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }

        http_client = self._get_http_client()
        full_text: list[str] = []
        tool_calls: list[LLMToolCall] = []
        active_tool: dict[str, str] | None = None
        tokens_in = 0
        tokens_out = 0
        ttft_ms = 0

        async with http_client.stream(
            "POST", url, headers=headers, json=body, timeout=float(entry.timeout_s)
        ) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line.startswith("data: "):
                    continue
                raw = line[6:].strip()
                if not raw or raw == "[DONE]":
                    continue
                ev_data = json.loads(raw)
                ev_type = ev_data.get("type")

                if ev_type == "message_start":
                    usage = ev_data.get("message", {}).get("usage", {})
                    base_in = int(usage.get("input_tokens", 0) or 0)
                    cache_read = int(usage.get("cache_read_input_tokens", 0) or 0)
                    cache_create = int(usage.get("cache_creation_input_tokens", 0) or 0)
                    tokens_in = base_in + cache_read + cache_create or tokens_in
                elif ev_type == "content_block_start":
                    cb = ev_data.get("content_block", {})
                    if cb.get("type") == "tool_use":
                        active_tool = {
                            "id": cb.get("id", ""),
                            "name": cb.get("name", ""),
                            "arguments": "",
                        }
                elif ev_type == "content_block_delta":
                    delta = ev_data.get("delta", {})
                    if delta.get("type") == "text_delta":
                        txt = delta.get("text", "")
                        if txt:
                            if ttft_ms == 0:
                                ttft_ms = int((time.perf_counter() - t0) * 1000)
                            full_text.append(txt)
                            yield LLMStreamEvent(type="text_delta", text=txt)
                    elif delta.get("type") == "input_json_delta" and active_tool is not None:
                        active_tool["arguments"] += delta.get("partial_json", "")
                elif ev_type == "content_block_stop" and active_tool is not None:
                    tool_calls.append(
                        LLMToolCall(
                            id=active_tool["id"],
                            name=active_tool["name"],
                            arguments=active_tool["arguments"] or "{}",
                        )
                    )
                    active_tool = None
                elif ev_type == "message_delta":
                    usage = ev_data.get("usage", {})
                    tokens_out = usage.get("output_tokens", tokens_out)

        latency_ms = int((time.perf_counter() - t0) * 1000)
        if ttft_ms == 0:
            ttft_ms = latency_ms
        cost_est = estimate_cost_usd(entry.model, tokens_in, tokens_out, entry)

        await self._record_usage(
            session=session,
            profile=profile,
            model=entry.model,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cost_est=cost_est,
            latency_ms=latency_ms,
            sensitivity_max=sensitivity_max,
            ok=1,
        )

        yield LLMStreamEvent(
            type="done",
            response=LLMResponse(
                text="".join(full_text),
                tool_calls=tool_calls,
                model_used=entry.model,
                profile=profile,
                tokens_in=tokens_in,
                tokens_out=tokens_out,
                cost_est=cost_est,
                latency_ms=latency_ms,
                ttft_ms=ttft_ms,
            ),
        )

    async def chat(
        self,
        profile: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        response_format: dict[str, Any] | None = None,
        sensitivity_max: str = "normal",
        session: AsyncSession | None = None,
    ) -> LLMResponse:
        """طلب محادثة غير متدفق (للتوافق والتصنيف السريع) مع سلسلة البدائل وتجمع الاتصالات."""
        if profile not in self.config.profiles:
            raise ValueError(f"Unknown LLM profile: {profile}")

        profile_config = self.config.profiles[profile]
        if not profile_config.chain:
            raise ValueError(f"Profile {profile} has no configured chain entries")

        if session:
            budget_ok, _ = await check_budget_available(
                session, self.config.policy.daily_token_budget
            )
            if not budget_ok:
                raise ValueError("Daily LLM token budget exceeded (R-18)")

        errors: list[str] = []

        for entry in profile_config.chain:
            if not self._check_entry_policies(
                profile, profile_config.cloud, entry, sensitivity_max
            ):
                continue

            api_key = self.get_api_key(entry)
            t0 = time.perf_counter()

            try:
                cli_prov = resolve_cli_provider(entry.provider, entry.base_url)
                if cli_prov is not None:
                    cli_chunks: list[str] = []
                    async for delta in stream_cli_provider(
                        provider=cli_prov,
                        model=entry.model,
                        messages=messages,
                        timeout_s=max(entry.timeout_s, 90),
                    ):
                        cli_chunks.append(delta)
                    cli_latency = int((time.perf_counter() - t0) * 1000)
                    full_cli = "".join(cli_chunks)
                    await self._record_usage(
                        session=session,
                        profile=profile,
                        model=f"{cli_prov}:{entry.model}",
                        tokens_in=0,
                        tokens_out=0,
                        cost_est=0.0,
                        latency_ms=cli_latency,
                        sensitivity_max=sensitivity_max,
                        ok=1,
                    )
                    return LLMResponse(
                        text=full_cli,
                        tool_calls=[],
                        model_used=f"{cli_prov}:{entry.model}",
                        profile=profile,
                        tokens_in=0,
                        tokens_out=0,
                        cost_est=0.0,
                        latency_ms=cli_latency,
                        ttft_ms=cli_latency,
                    )

                if entry.provider == "anthropic":
                    final_resp: LLMResponse | None = None
                    async for ev in self._stream_anthropic(
                        entry=entry,
                        api_key=api_key,
                        profile=profile,
                        messages=messages,
                        tools=tools if (tools and profile_config.tools) else None,
                        sensitivity_max=sensitivity_max,
                        session=session,
                        t0=t0,
                    ):
                        if ev.type == "done" and ev.response is not None:
                            final_resp = ev.response
                    if final_resp is not None:
                        return final_resp
                    raise RuntimeError("Anthropic stream ended without final response")

                client = self._get_openai_client(entry, api_key)
                kwargs: dict[str, Any] = {
                    "model": entry.model,
                    "messages": messages,
                }
                if tools and profile_config.tools:
                    kwargs["tools"] = tools
                if response_format:
                    kwargs["response_format"] = response_format

                resp = await client.chat.completions.create(**kwargs)
                latency_ms = int((time.perf_counter() - t0) * 1000)

                choice = resp.choices[0]
                text_content = choice.message.content or ""

                tool_calls: list[LLMToolCall] = []
                if choice.message.tool_calls:
                    for tc in choice.message.tool_calls:
                        tool_calls.append(
                            LLMToolCall(
                                id=tc.id,
                                name=tc.function.name,
                                arguments=tc.function.arguments,
                            )
                        )

                tokens_in = resp.usage.prompt_tokens if resp.usage else 0
                tokens_out = resp.usage.completion_tokens if resp.usage else 0
                cost_est = estimate_cost_usd(entry.model, tokens_in, tokens_out, entry)

                await self._record_usage(
                    session=session,
                    profile=profile,
                    model=entry.model,
                    tokens_in=tokens_in,
                    tokens_out=tokens_out,
                    cost_est=cost_est,
                    latency_ms=latency_ms,
                    sensitivity_max=sensitivity_max,
                    ok=1,
                )

                return LLMResponse(
                    text=text_content,
                    tool_calls=tool_calls,
                    model_used=entry.model,
                    profile=profile,
                    tokens_in=tokens_in,
                    tokens_out=tokens_out,
                    cost_est=cost_est,
                    latency_ms=latency_ms,
                    ttft_ms=latency_ms,
                )

            except SecurityPolicyViolationError:
                raise
            except Exception as e:
                latency_ms = int((time.perf_counter() - t0) * 1000)
                err_msg = f"{type(e).__name__}: {e}"
                errors.append(f"Entry {entry.model} failed: {err_msg}")
                logger.error(
                    "llm_chain_entry_failed",
                    profile=profile,
                    model=entry.model,
                    error=err_msg,
                )
                await self._record_usage(
                    session=session,
                    profile=profile,
                    model=entry.model,
                    tokens_in=0,
                    tokens_out=0,
                    cost_est=0.0,
                    latency_ms=latency_ms,
                    sensitivity_max=sensitivity_max,
                    ok=0,
                    error=err_msg,
                )

        # إذا فشل البروفايل السريع (fast)، نتراجع تلقائياً إلى البروفايل الرئيسي (reasoner) بدون تعطيل المحادثة
        if profile == "fast" and "reasoner" in self.config.profiles:
            reasoner_prof = self.config.profiles.get("reasoner")
            if reasoner_prof and reasoner_prof.enabled and reasoner_prof.chain:
                return await self.chat(
                    profile="reasoner",
                    messages=messages,
                    tools=tools,
                    sensitivity_max=sensitivity_max,
                    session=session,
                )

        raise RuntimeError(
            f"All LLM chain entries failed for profile '{profile}': {'; '.join(errors)}"
        )


async def test_model_connection(
    base_url: str,
    model: str,
    api_key: str | None = None,
    timeout_s: int = 15,
    provider: str | None = None,
) -> dict[str, Any]:
    """اختبار توافق واستجابة نموذج ذكاء اصطناعي (OpenAI-compat / Anthropic / Local CLI)."""
    cli_prov = resolve_cli_provider(provider or "", base_url)
    if cli_prov is not None:
        return await test_cli_provider(cli_prov, model=model, timeout_s=max(timeout_s, 25))

    effective_key = (api_key or "").strip() or "dummy-key"
    base = base_url.rstrip("/")

    # دعم اختبار Anthropic Messages API الأصلي مباشرة
    if provider == "anthropic" or "api.anthropic.com" in base.lower():
        start_t = time.perf_counter()
        url = f"{base}/messages" if base.endswith("/v1") else f"{base}/v1/messages"
        try:
            async with httpx.AsyncClient(timeout=float(timeout_s)) as hclient:
                anth_resp = await hclient.post(
                    url,
                    headers={
                        "x-api-key": effective_key,
                        "anthropic-version": "2023-06-01",
                        "content-type": "application/json",
                    },
                    json={
                        "model": model,
                        "max_tokens": 40,
                        "messages": [
                            {"role": "user", "content": "مرحباً سند، هل أنت متصل؟ أجب باقتضاب."}
                        ],
                    },
                )
                anth_resp.raise_for_status()
                data = anth_resp.json()
                blocks = data.get("content", [])
                txt = "".join(
                    str(b.get("text", ""))
                    for b in blocks
                    if isinstance(b, dict) and b.get("type") == "text"
                )
                return {
                    "ok": True,
                    "latency_ms": int((time.perf_counter() - start_t) * 1000),
                    "sample_response": txt.strip(),
                    "model_reported": data.get("model", model),
                }
        except Exception as e:
            return {
                "ok": False,
                "latency_ms": int((time.perf_counter() - start_t) * 1000),
                "error": f"{type(e).__name__}: {e}",
            }

    client = AsyncOpenAI(
        base_url=base,
        api_key=effective_key,
        timeout=float(timeout_s),
    )
    start_t = time.perf_counter()
    try:
        resp = await client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": "أنت السكرتير الشخصي الذكي (سند). أجب باقتضاب شديد."},
                {"role": "user", "content": "مرحباً سند، هل أنت متصل وجاهز للعمل؟"},
            ],
            max_tokens=60,
        )
        latency_ms = int((time.perf_counter() - start_t) * 1000)
        content = resp.choices[0].message.content or ""
        return {
            "ok": True,
            "latency_ms": latency_ms,
            "sample_response": content.strip(),
            "model_reported": resp.model or model,
        }
    except Exception as e:
        latency_ms = int((time.perf_counter() - start_t) * 1000)
        return {
            "ok": False,
            "latency_ms": latency_ms,
            "error": f"{type(e).__name__}: {e}",
        }
    finally:
        await client.close()
