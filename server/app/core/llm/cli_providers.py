"""دعم المزودين المتعددين (20+ مزود سحابي ومحلي) وبوابات OmniRoute ووكلاء CLI المحليين (T3-Code style).

يتيح لسند الاتصال عبر:
1. واجهات API السحابية (OpenAI, Anthropic, Gemini, DeepSeek, OpenRouter, Groq, xAI, Mistral, إلخ).
2. بوابات الاشتراكات والنماذج المحلية (OmniRoute, Ollama, LM Studio, LiteLLM, vLLM).
3. وكلاء CLI المثبّتين محلياً بدون مفتاح API (Claude Code, OpenCode, Gemini CLI, Codex CLI).
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import time
from collections.abc import AsyncGenerator
from typing import Any

import httpx

CLI_PROVIDER_IDS = frozenset({"cli_claude", "cli_opencode", "cli_gemini", "cli_codex"})

# دليل شامل بأكثر من 22 مزود ذكاء اصطناعي (سحابي + بوابات اشتراكات/محلية + CLI مباشر)
PROVIDER_CATALOG: list[dict[str, Any]] = [
    # --- 1. بوابات الاشتراكات والتشغيل المحلي (OmniRoute / Ollama / LM Studio) ---
    {
        "id": "omniroute",
        "name": "OmniRoute (بوابة الاشتراكات / Antigravity)",
        "category": "local_gateway",
        "provider": "openai_compat",
        "base_url": "http://127.0.0.1:20128/v1",
        "default_model": "auto",
        "requires_key": False,
        "key_hint": "اختياري (مفتاح OmniRoute المحلي إن فُعّل)",
        "description": "يربط اشتراكات Antigravity وClaude وCodex وGemini عبر بوابة موحّدة مع تبديل تلقائي.",
    },
    {
        "id": "ollama",
        "name": "Ollama (محلي)",
        "category": "local_gateway",
        "provider": "ollama",
        "base_url": "http://127.0.0.1:11434/v1",
        "default_model": "qwen2.5:7b",
        "requires_key": False,
        "key_hint": "بدون مفتاح",
        "description": "تشغيل نماذج مفتوحة المصدر محلياً على جهازك بخصوصية 100%.",
    },
    {
        "id": "lmstudio",
        "name": "LM Studio (محلي)",
        "category": "local_gateway",
        "provider": "openai_compat",
        "base_url": "http://127.0.0.1:1234/v1",
        "default_model": "local-model",
        "requires_key": False,
        "key_hint": "بدون مفتاح",
        "description": "خادم LM Studio المحلي المتوافق مع OpenAI API.",
    },
    {
        "id": "litellm",
        "name": "LiteLLM Proxy",
        "category": "local_gateway",
        "provider": "openai_compat",
        "base_url": "http://127.0.0.1:4000/v1",
        "default_model": "gpt-4o",
        "requires_key": False,
        "key_hint": "مفتاح LiteLLM Master Key إن وُجد",
        "description": "بوابة LiteLLM الموحدة لإدارة أكثر من 100 نموذج خلف عنوان واحد.",
    },
    {
        "id": "vllm",
        "name": "vLLM / LocalAI",
        "category": "local_gateway",
        "provider": "openai_compat",
        "base_url": "http://127.0.0.1:8001/v1",
        "default_model": "default",
        "requires_key": False,
        "key_hint": "اختياري",
        "description": "استضافة نماذج محلية عالية الأداء عبر vLLM أو LocalAI.",
    },
    # --- 2. وكلاء CLI المحليون (بأسلوب T3 Code — اشتراكك مباشرة بدون مفتاح API) ---
    {
        "id": "cli_claude",
        "name": "Claude Code CLI (اشتراك مباشر)",
        "category": "local_cli",
        "provider": "cli_claude",
        "base_url": "cli://claude",
        "default_model": "sonnet",
        "requires_key": False,
        "binary": "claude",
        "key_hint": "يستخدم جلسة claude login مباشرة",
        "description": "يتصل بأداة Claude Code المثبّتة على جهازك مباشرة باستخدام اشتراكك.",
    },
    {
        "id": "cli_opencode",
        "name": "OpenCode CLI (اشتراك مباشر)",
        "category": "local_cli",
        "provider": "cli_opencode",
        "base_url": "cli://opencode",
        "default_model": "default",
        "requires_key": False,
        "binary": "opencode",
        "key_hint": "يستخدم حسابات OpenCode المربوطة محلياً",
        "description": "يتصل بـ OpenCode CLI المثبّت محلياً ويدعم جميع المزودين المربوطين به.",
    },
    {
        "id": "cli_gemini",
        "name": "Gemini CLI (حساب Google)",
        "category": "local_cli",
        "provider": "cli_gemini",
        "base_url": "cli://gemini",
        "default_model": "gemini-2.5-pro",
        "requires_key": False,
        "binary": "gemini",
        "key_hint": "يستخدم تسجيل دخول Gemini CLI مباشرة",
        "description": "يتصل بأداة Google Gemini CLI المثبّتة محلياً بحصتك المجانية أو المدفوعة.",
    },
    {
        "id": "cli_codex",
        "name": "Codex CLI (اشتراك ChatGPT)",
        "category": "local_cli",
        "provider": "cli_codex",
        "base_url": "cli://codex",
        "default_model": "o4-mini",
        "requires_key": False,
        "binary": "codex",
        "key_hint": "يستخدم جلسة codex login مباشرة",
        "description": "يتصل بـ OpenAI Codex CLI مباشرة عبر اشتراكك في ChatGPT Plus/Pro.",
    },
    # --- 3. مزودو السحابة الرسميون (Cloud APIs) ---
    {
        "id": "openai",
        "name": "OpenAI",
        "category": "cloud",
        "provider": "openai_compat",
        "base_url": "https://api.openai.com/v1",
        "default_model": "gpt-4.1",
        "requires_key": True,
        "key_hint": "sk-...",
        "description": "GPT-4.1 وGPT-4o وo3 وo4-mini مباشرة من OpenAI.",
    },
    {
        "id": "anthropic",
        "name": "Anthropic Claude",
        "category": "cloud",
        "provider": "anthropic",
        "base_url": "https://api.anthropic.com",
        "default_model": "claude-sonnet-4-20250514",
        "requires_key": True,
        "key_hint": "sk-ant-...",
        "description": "Claude Sonnet 4 وOpus وHaiku عبر Messages API الأصلي.",
    },
    {
        "id": "gemini",
        "name": "Google Gemini",
        "category": "cloud",
        "provider": "openai_compat",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "default_model": "gemini-2.5-flash",
        "requires_key": True,
        "key_hint": "AIza...",
        "description": "Gemini 2.5 Pro وFlash بسرعة عالية وسياق ضخم.",
    },
    {
        "id": "deepseek",
        "name": "DeepSeek",
        "category": "cloud",
        "provider": "openai_compat",
        "base_url": "https://api.deepseek.com/v1",
        "default_model": "deepseek-chat",
        "requires_key": True,
        "key_hint": "sk-...",
        "description": "DeepSeek-V3 وDeepSeek-R1 بتكلفة اقتصادية وأداء قوي.",
    },
    {
        "id": "openrouter",
        "name": "OpenRouter",
        "category": "cloud",
        "provider": "openai_compat",
        "base_url": "https://openrouter.ai/api/v1",
        "default_model": "anthropic/claude-sonnet-4",
        "requires_key": True,
        "key_hint": "sk-or-...",
        "description": "وصول فوري إلى أكثر من 300 نموذج من جميع الشركات بمفتاح واحد.",
    },
    {
        "id": "groq",
        "name": "Groq",
        "category": "cloud",
        "provider": "openai_compat",
        "base_url": "https://api.groq.com/openai/v1",
        "default_model": "llama-3.3-70b-versatile",
        "requires_key": True,
        "key_hint": "gsk_...",
        "description": "أسرع استجابة فورية لنماذج Llama وQwen وMixtral.",
    },
    {
        "id": "xai",
        "name": "xAI Grok",
        "category": "cloud",
        "provider": "openai_compat",
        "base_url": "https://api.x.ai/v1",
        "default_model": "grok-3-mini",
        "requires_key": True,
        "key_hint": "xai-...",
        "description": "نماذج Grok 3 الرسمية من xAI.",
    },
    {
        "id": "mistral",
        "name": "Mistral AI",
        "category": "cloud",
        "provider": "openai_compat",
        "base_url": "https://api.mistral.ai/v1",
        "default_model": "mistral-large-latest",
        "requires_key": True,
        "key_hint": "مفتاح Mistral API",
        "description": "Mistral Large وCodestral وSmall من Mistral AI.",
    },
    {
        "id": "together",
        "name": "Together AI",
        "category": "cloud",
        "provider": "openai_compat",
        "base_url": "https://api.together.xyz/v1",
        "default_model": "meta-llama/Llama-3.3-70B-Instruct-Turbo",
        "requires_key": True,
        "key_hint": "مفتاح Together API",
        "description": "استضافة عالية السرعة لأقوى النماذج المفتوحة (Llama, DeepSeek, Qwen).",
    },
    {
        "id": "fireworks",
        "name": "Fireworks AI",
        "category": "cloud",
        "provider": "openai_compat",
        "base_url": "https://api.fireworks.ai/inference/v1",
        "default_model": "accounts/fireworks/models/deepseek-v3",
        "requires_key": True,
        "key_hint": "fw_...",
        "description": "استدلال فائق السرعة لنماذج DeepSeek وQwen وLlama.",
    },
    {
        "id": "perplexity",
        "name": "Perplexity",
        "category": "cloud",
        "provider": "openai_compat",
        "base_url": "https://api.perplexity.ai",
        "default_model": "sonar-pro",
        "requires_key": True,
        "key_hint": "pplx-...",
        "description": "نماذج Sonar المدمجة بالبحث المباشر في الإنترنت.",
    },
    {
        "id": "cerebras",
        "name": "Cerebras",
        "category": "cloud",
        "provider": "openai_compat",
        "base_url": "https://api.cerebras.ai/v1",
        "default_model": "llama-3.3-70b",
        "requires_key": True,
        "key_hint": "csk-...",
        "description": "سرعة توليد غير مسبوقة على شرائح Wafer-Scale.",
    },
    {
        "id": "qwen",
        "name": "Qwen (Alibaba DashScope)",
        "category": "cloud",
        "provider": "openai_compat",
        "base_url": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
        "default_model": "qwen-max",
        "requires_key": True,
        "key_hint": "sk-...",
        "description": "نماذج Qwen Max وQwen Plus بدعم ممتاز للعربية والبرمجة.",
    },
    {
        "id": "moonshot",
        "name": "Moonshot (Kimi)",
        "category": "cloud",
        "provider": "openai_compat",
        "base_url": "https://api.moonshot.ai/v1",
        "default_model": "kimi-k2-0711-preview",
        "requires_key": True,
        "key_hint": "sk-...",
        "description": "نماذج Kimi K2 طويلة السياق من Moonshot AI.",
    },
    {
        "id": "zhipu",
        "name": "Zhipu AI (GLM)",
        "category": "cloud",
        "provider": "openai_compat",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "default_model": "glm-4-plus",
        "requires_key": True,
        "key_hint": "مفتاح Zhipu API",
        "description": "نماذج GLM-4 Plus من Zhipu AI.",
    },
]

_CLI_BINARY_MAP: dict[str, tuple[str, ...]] = {
    "cli_claude": ("claude", "claude.cmd", "claude.exe"),
    "cli_opencode": ("opencode", "opencode.cmd", "opencode.exe"),
    "cli_gemini": ("gemini", "gemini.cmd", "gemini.exe"),
    "cli_codex": ("codex", "codex.cmd", "codex.exe"),
}


def resolve_cli_provider(provider: str, base_url: str = "") -> str | None:
    """تحديد معرف مزود CLI إن كان المدخل يشير إلى أداة محلية."""
    p = (provider or "").strip().lower()
    if p in CLI_PROVIDER_IDS:
        return p
    u = (base_url or "").strip().lower()
    if u.startswith("cli://"):
        name = u.removeprefix("cli://").strip("/")
        candidate = f"cli_{name}"
        if candidate in CLI_PROVIDER_IDS:
            return candidate
    return None


def find_cli_binary(provider: str) -> str | None:
    """البحث الآمن عن الملف التنفيذي لأداة CLI في PATH."""
    candidates = _CLI_BINARY_MAP.get(provider, ())
    for cand in candidates:
        found = shutil.which(cand)
        if found:
            return found
    return None


def _format_messages_for_cli(messages: list[dict[str, Any]]) -> tuple[str, str]:
    """تحويل قائمة الرسائل إلى تعليمات نظام + سياق حوار واضح لأدوات CLI."""
    sys_parts: list[str] = []
    convo_parts: list[str] = []
    for m in messages:
        role = str(m.get("role", "user"))
        content = m.get("content")
        if isinstance(content, list):
            parts = [str(p.get("text", "")) for p in content if isinstance(p, dict)]
            text = "\n".join(x for x in parts if x).strip()
        else:
            text = str(content or "").strip()
        if not text:
            continue
        if role == "system":
            sys_parts.append(text)
        elif role == "assistant":
            convo_parts.append(f"Assistant:\n{text}")
        elif role == "tool":
            convo_parts.append(f"Tool Result:\n{text}")
        else:
            convo_parts.append(f"User:\n{text}")

    system_prompt = "\n\n".join(sys_parts).strip()
    if len(convo_parts) == 1 and convo_parts[0].startswith("User:\n"):
        user_prompt = convo_parts[0].removeprefix("User:\n")
    else:
        user_prompt = "\n\n".join(convo_parts[-16:]).strip()
    return system_prompt, user_prompt


def _build_cli_command(
    provider: str,
    binary: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
) -> tuple[list[str], str | None]:
    """بناء سطر الأوامر الآمن (بدون shell) لكل أداة CLI محلية."""
    clean_model = (model or "").strip()
    if clean_model.lower() in ("", "default", "auto"):
        clean_model = ""

    combined_prompt = (
        f"[System Instructions]\n{system_prompt}\n\n{user_prompt}" if system_prompt else user_prompt
    )

    if provider == "cli_claude":
        cmd = [binary, "-p", "--output-format", "stream-json", "--verbose"]
        if clean_model:
            cmd.extend(["--model", clean_model])
        if system_prompt:
            cmd.extend(["--append-system-prompt", system_prompt[:6000]])
        return cmd, user_prompt

    if provider == "cli_opencode":
        cmd = [binary, "run"]
        if clean_model:
            cmd.extend(["-m", clean_model])
        cmd.append(combined_prompt)
        return cmd, None

    if provider == "cli_gemini":
        cmd = [binary, "-p", combined_prompt]
        if clean_model:
            cmd.extend(["-m", clean_model])
        return cmd, None

    if provider == "cli_codex":
        cmd = [binary, "exec", "--skip-git-repo-check"]
        if clean_model:
            cmd.extend(["-m", clean_model])
        cmd.append("-")
        return cmd, combined_prompt

    raise ValueError(f"Unsupported CLI provider: {provider}")


def _extract_claude_stream_text(line: str, emitted_len: int) -> tuple[str, int]:
    """استخراج أجزاء النص الحية من مخرجات claude stream-json دون تكرار."""
    try:
        ev = json.loads(line)
    except Exception:
        return "", emitted_len

    ev_type = ev.get("type")
    if ev_type == "content_block_delta":
        delta = ev.get("delta", {})
        if delta.get("type") == "text_delta":
            txt = str(delta.get("text", ""))
            return txt, emitted_len + len(txt)

    if ev_type == "assistant":
        msg = ev.get("message", {})
        blocks = msg.get("content") if isinstance(msg, dict) else None
        if isinstance(blocks, list):
            full = "".join(
                str(b.get("text", ""))
                for b in blocks
                if isinstance(b, dict) and b.get("type") == "text"
            )
            if len(full) > emitted_len:
                return full[emitted_len:], len(full)

    if ev_type == "result" and emitted_len == 0:
        res_text = str(ev.get("result") or "")
        if res_text:
            return res_text, len(res_text)

    return "", emitted_len


async def stream_cli_provider(
    provider: str,
    model: str,
    messages: list[dict[str, Any]],
    timeout_s: int = 120,
) -> AsyncGenerator[str, None]:
    """تشغيل أداة CLI محلية وبث نص الرد الحي بدون الحاجة لمفتاح API."""
    binary = find_cli_binary(provider)
    if not binary:
        raise RuntimeError(
            f"أداة CLI ({provider.removeprefix('cli_')}) غير مثبّتة أو غير موجودة في PATH على الخادم."
        )

    system_prompt, user_prompt = _format_messages_for_cli(messages)
    cmd, stdin_text = _build_cli_command(provider, binary, model, system_prompt, user_prompt)

    env = os.environ.copy()
    env.setdefault("NO_COLOR", "1")
    env.setdefault("TERM", "dumb")

    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdin=asyncio.subprocess.PIPE if stdin_text is not None else asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=env,
    )

    try:
        if stdin_text is not None and proc.stdin is not None:
            proc.stdin.write(stdin_text.encode("utf-8"))
            await proc.stdin.drain()
            proc.stdin.close()

        assert proc.stdout is not None
        deadline = time.monotonic() + max(10, timeout_s)
        emitted_len = 0

        if provider == "cli_claude":
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError(f"انتهت مهلة تنفيذ {provider} ({timeout_s}s)")
                raw_line = await asyncio.wait_for(proc.stdout.readline(), timeout=remaining)
                if not raw_line:
                    break
                line = raw_line.decode("utf-8", errors="replace").strip()
                if not line:
                    continue
                delta, emitted_len = _extract_claude_stream_text(line, emitted_len)
                if delta:
                    yield delta
        else:
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError(f"انتهت مهلة تنفيذ {provider} ({timeout_s}s)")
                chunk = await asyncio.wait_for(proc.stdout.read(256), timeout=remaining)
                if not chunk:
                    break
                text = chunk.decode("utf-8", errors="replace")
                if text:
                    emitted_len += len(text)
                    yield text

        remaining = max(1.0, deadline - time.monotonic())
        rc = await asyncio.wait_for(proc.wait(), timeout=remaining)
        if rc != 0 and emitted_len == 0:
            stderr_raw = await proc.stderr.read() if proc.stderr else b""
            err_detail = stderr_raw.decode("utf-8", errors="replace").strip()[:400]
            raise RuntimeError(
                f"فشل تشغيل {provider} (رمز {rc}): {err_detail or 'تأكد من تسجيل الدخول داخل الأداة.'}"
            )
    finally:
        if proc.returncode is None:
            try:
                proc.kill()
                await proc.wait()
            except Exception:
                pass


async def test_cli_provider(
    provider: str, model: str = "default", timeout_s: int = 30
) -> dict[str, Any]:
    """اختبار أداة CLI محلية والتحقق من استجابتها."""
    t0 = time.perf_counter()
    try:
        chunks: list[str] = []
        async for delta in stream_cli_provider(
            provider=provider,
            model=model,
            messages=[
                {"role": "system", "content": "أجب بكلمة واحدة فقط."},
                {"role": "user", "content": "قل: جاهز"},
            ],
            timeout_s=timeout_s,
        ):
            chunks.append(delta)
            if sum(len(c) for c in chunks) > 120:
                break
        latency_ms = int((time.perf_counter() - t0) * 1000)
        sample = "".join(chunks).strip()
        return {
            "ok": bool(sample),
            "latency_ms": latency_ms,
            "sample_response": sample[:120],
            "model_reported": model or provider,
            **({} if sample else {"error": "لم يُرجع الوكيل أي رد نصي."}),
        }
    except Exception as exc:
        return {
            "ok": False,
            "latency_ms": int((time.perf_counter() - t0) * 1000),
            "error": str(exc),
        }


async def _probe_http_gateway(
    gateway_id: str,
    name: str,
    provider_type: str,
    urls: list[str],
) -> dict[str, Any]:
    """فحص سريع لبوابة محلية (OmniRoute / Ollama / LM Studio / LiteLLM / vLLM)."""
    async with httpx.AsyncClient(timeout=httpx.Timeout(1.2, connect=0.7)) as client:
        for base in urls:
            try:
                resp = await client.get(f"{base.rstrip('/')}/models")
                if resp.status_code == 200:
                    data = resp.json()
                    raw = data.get("data") or data.get("models") or []
                    models = [
                        str(m.get("id") or m.get("name"))
                        for m in raw
                        if isinstance(m, dict) and (m.get("id") or m.get("name"))
                    ][:40]
                    return {
                        "id": gateway_id,
                        "name": name,
                        "kind": "local_gateway",
                        "provider": provider_type,
                        "available": True,
                        "base_url": base.rstrip("/"),
                        "models": models,
                        "default_model": models[0] if models else "auto",
                    }
            except Exception:
                continue
    return {
        "id": gateway_id,
        "name": name,
        "kind": "local_gateway",
        "provider": provider_type,
        "available": False,
        "base_url": urls[0].rstrip("/"),
        "models": [],
        "default_model": "auto",
    }


async def discover_local_providers() -> dict[str, Any]:
    """اكتشاف تلقائي للبوابات المحلية (OmniRoute, Ollama, LM Studio...) وأدوات CLI (Claude Code, OpenCode...)."""
    in_docker = os.path.exists("/.dockerenv")
    hosts = ["127.0.0.1", "host.docker.internal"] if in_docker else ["127.0.0.1"]

    gateway_specs = [
        ("omniroute", "OmniRoute (Antigravity / Subscriptions)", "openai_compat", 20128, "/v1"),
        ("ollama", "Ollama", "ollama", 11434, "/v1"),
        ("lmstudio", "LM Studio", "openai_compat", 1234, "/v1"),
        ("litellm", "LiteLLM Proxy", "openai_compat", 4000, "/v1"),
        ("vllm", "vLLM / LocalAI", "openai_compat", 8001, "/v1"),
    ]

    tasks = [
        _probe_http_gateway(
            gid,
            gname,
            gprov,
            [f"http://{h}:{port}{suffix}" for h in hosts],
        )
        for gid, gname, gprov, port, suffix in gateway_specs
    ]
    gateways = await asyncio.gather(*tasks)

    clis: list[dict[str, Any]] = []
    for entry in PROVIDER_CATALOG:
        if entry["category"] != "local_cli":
            continue
        pid = entry["id"]
        binary_path = find_cli_binary(pid)
        clis.append(
            {
                "id": pid,
                "name": entry["name"],
                "kind": "local_cli",
                "provider": pid,
                "available": bool(binary_path),
                "binary_path": binary_path or "",
                "base_url": entry["base_url"],
                "default_model": entry["default_model"],
                "models": [entry["default_model"]],
            }
        )

    detected_count = sum(1 for g in gateways if g["available"]) + sum(
        1 for c in clis if c["available"]
    )
    return {
        "in_docker": in_docker,
        "detected_count": detected_count,
        "gateways": gateways,
        "clis": clis,
    }
