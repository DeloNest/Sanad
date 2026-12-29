"""مسار واجهة الويب ولوحة التحكم المركزية لسند (Web Dashboard & Pairing Hub)."""

import os
import secrets
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.security import require_web_auth
from app.core.audit import append_audit_log, verify_audit_chain
from app.core.crypto import hash_with_pepper
from app.core.llm.client import LLMClient, test_model_connection
from app.core.llm.profiles import (
    ModelsConfig,
    ProfileConfig,
    load_models_config,
    save_models_config,
)
from app.core.safety.sandbox import validate_outbound_url
from app.db.base import get_db_session
from app.db.models import AppPolicy, Device, Event, PairingCode

router = APIRouter(tags=["web"])


class NewPairingCodeResponse(BaseModel):
    """بيانات رمز الاقتران الجديد المتولد من لوحة الويب."""

    code: str
    server_url: str
    expires_at: str
    qr_payload: str


class WebStatsResponse(BaseModel):
    """إحصائيات النظام ولوحة التحكم."""

    status: str
    database: str
    devices_count: int
    policies_count: int
    events_count: int
    audit_chain_valid: bool
    audit_chain_message: str


class TestModelRequest(BaseModel):
    """طلب فحص نموذج الذكاء الاصطناعي."""

    base_url: str
    model: str
    api_key: str | None = None
    timeout_s: int = 15


class UpdateModelsRequest(BaseModel):
    """طلب تحديث نماذج وسياسات السكرتير."""

    profiles: dict[str, Any]
    policy: dict[str, Any]


class WebChatRequest(BaseModel):
    """طلب محادثة من لوحة الويب مع دعم الجلسات والمرفقات."""

    message: str
    conversation_id: str | None = None
    attachments: list[dict[str, Any]] = Field(default_factory=list)


class WebChatResponse(BaseModel):
    """رد السكرتير في محادثة الويب."""

    reply: str
    model_used: str
    latency_ms: int
    conversation_id: str | None = None


@lru_cache
def get_dashboard_html() -> str:
    """قراءة قالب واجهة المستخدم التنفيذية من الملف."""
    html_file = Path(__file__).parent / "index.html"
    return html_file.read_text(encoding="utf-8")


@router.post(
    "/v1/web/pairing-code",
    response_model=NewPairingCodeResponse,
    status_code=status.HTTP_201_CREATED,
)
async def generate_web_pairing_code(
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> NewPairingCodeResponse:
    """توليد كود اقتران مؤقت جديد لربط تطبيق الجوال مباشرة من لوحة التحكم."""
    raw_code = secrets.token_hex(16).upper()
    code_hash = hash_with_pepper(raw_code)

    now = datetime.now(UTC)
    expires = datetime.fromtimestamp(now.timestamp() + 10 * 60, tz=UTC)

    pairing_entry = PairingCode(
        code_hash=code_hash,
        created_at=now.isoformat(),
        expires_at=expires.isoformat(),
    )
    session.add(pairing_entry)

    await append_audit_log(
        session,
        actor="web_dashboard",
        event="web_pairing_code_generated",
        details={"expires_at": expires.isoformat()},
    )
    await session.commit()

    qr_payload = f'{{"server_url":"","code":"{raw_code}"}}'

    return NewPairingCodeResponse(
        code=raw_code,
        server_url="",
        expires_at=expires.isoformat(),
        qr_payload=qr_payload,
    )


@router.get("/v1/web/stats", response_model=WebStatsResponse)
async def get_web_stats(
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> WebStatsResponse:
    """إرجاع إحصائيات الخادم وصحة السجل والأجهزة المقترنة."""
    dev_count = await session.scalar(select(func.count(Device.id))) or 0
    pol_count = await session.scalar(select(func.count(AppPolicy.package))) or 0
    evt_count = await session.scalar(select(func.count(Event.id))) or 0

    is_valid, chain_msg = await verify_audit_chain(session)

    return WebStatsResponse(
        status="running",
        database="connected",
        devices_count=dev_count,
        policies_count=pol_count,
        events_count=evt_count,
        audit_chain_valid=is_valid,
        audit_chain_message=chain_msg,
    )


@router.get("/v1/web/devices")
async def get_web_devices(
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    """قائمة الأجهزة المقترنة بالخادم."""
    stmt = select(Device).order_by(Device.created_at.desc())
    res = await session.execute(stmt)
    devices = res.scalars().all()
    return [
        {
            "id": d.id,
            "name": d.name,
            "created_at": d.created_at,
            "last_seen_at": d.last_seen_at,
            "revoked_at": d.revoked_at,
            "app_version": d.app_version,
            "android_sdk": d.android_sdk,
        }
        for d in devices
    ]


@router.get("/v1/web/models")
async def get_web_models(
    _actor: str = Depends(require_web_auth),
) -> dict[str, Any]:
    """جلب إعدادات النماذج الحالية مع إزالة أي مفتاح API صريح (منع التسريب)."""
    config = load_models_config()
    dumped = config.model_dump(exclude_none=True)

    for _, p_val in dumped.get("profiles", {}).items():
        for entry in p_val.get("chain", []):
            raw = entry.pop("api_key", None)
            if raw:
                if len(raw) > 8:
                    entry["api_key_masked"] = raw[:4] + "••••" + raw[-4:]
                else:
                    entry["api_key_masked"] = "••••••••"
            else:
                entry["api_key_masked"] = ""

    presets = [
        {
            "id": "anthropic",
            "name": "Anthropic Claude (مباشر)",
            "provider": "anthropic",
            "base_url": "https://api.anthropic.com/v1",
            "reasoner_model": "claude-sonnet-4-20250514",
            "fast_model": "claude-3-5-haiku-latest",
            "requires_key": True,
        },
        {
            "id": "openai",
            "name": "OpenAI الرسمي (GPT-4o)",
            "provider": "openai_compat",
            "base_url": "https://api.openai.com/v1",
            "reasoner_model": "gpt-4o",
            "fast_model": "gpt-4o-mini",
            "requires_key": True,
        },
        {
            "id": "gemini",
            "name": "Google Gemini (OpenAI-Compat)",
            "provider": "gemini",
            "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
            "reasoner_model": "gemini-2.5-pro",
            "fast_model": "gemini-2.5-flash",
            "requires_key": True,
        },
        {
            "id": "ollama",
            "name": "Ollama محلي (بدون إنترنت وبخصوصية 100%)",
            "provider": "ollama",
            "base_url": "http://localhost:11434/v1",
            "reasoner_model": "qwen2.5:7b",
            "fast_model": "qwen2.5:3b",
            "requires_key": False,
        },
    ]

    return {
        "config": dumped,
        "presets": presets,
    }


@router.post("/v1/web/models")
async def update_web_models(
    req: UpdateModelsRequest,
    actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """تحديث ملف models.yaml وتطبيق الإعدادات على السكرتير فوراً مع حفظ المفاتيح ومنع التكرار."""
    try:
        old_config = load_models_config()
        old_keys_exact: dict[tuple[str, str], str] = {}
        old_keys_by_url: dict[str, str] = {}
        for prof in old_config.profiles.values():
            for e in prof.chain:
                if e.api_key and not e.api_key.startswith("***"):
                    bu = e.base_url.strip().rstrip("/")
                    old_keys_exact[(bu, e.model)] = e.api_key
                    old_keys_by_url[bu] = e.api_key

        new_config = ModelsConfig.model_validate({"profiles": req.profiles, "policy": req.policy})

        # جمع أحدث مفتاح حقيقي أدخله المستخدم لكل مزود في هذا الطلب
        fresh_keys_by_url: dict[str, str] = {}
        for prof in new_config.profiles.values():
            for e in prof.chain:
                bu = e.base_url.strip().rstrip("/")
                if bu == "https://api.deepseek.com":
                    bu = "https://api.deepseek.com/v1"
                e.base_url = bu
                if (
                    e.api_key
                    and not e.api_key.startswith("***")
                    and not e.api_key.startswith("•••")
                ):
                    fresh_keys_by_url[bu] = e.api_key.strip()

        for prof in new_config.profiles.values():
            deduped: list[Any] = []
            seen: set[tuple[str, str]] = set()
            for e in prof.chain:
                bu = e.base_url
                is_masked = (
                    not e.api_key or e.api_key.startswith("***") or e.api_key.startswith("•••")
                )
                if is_masked:
                    e.api_key = (
                        fresh_keys_by_url.get(bu)
                        or old_keys_exact.get((bu, e.model))
                        or old_keys_by_url.get(bu)
                    )
                else:
                    e.api_key = (e.api_key or "").strip()
                sig = (bu, e.model)
                if sig not in seen:
                    seen.add(sig)
                    deduped.append(e)
            prof.chain = deduped

        # إذا كان reasoner مهيئاً و fast لا يزال على القالب الافتراضي غير المهيأ، ننسخ أول نموذج فعّال إلى fast تلقائياً
        r_prof = new_config.profiles.get("reasoner")
        f_prof = new_config.profiles.get("fast")
        if (
            r_prof
            and r_prof.chain
            and f_prof
            and (
                not f_prof.chain
                or all(
                    e.model in ("auto/best-fast", "auto/best-chat", "deepseek-flash")
                    for e in f_prof.chain
                )
            )
        ):
            f_prof.chain = [r_prof.chain[0].model_copy()]

        save_models_config(new_config)

        from app.core.agent.loop import agent_runner
        from app.core.audio.stt import stt_provider

        await agent_runner.llm.aclose()
        agent_runner.llm = LLMClient(config=new_config)
        stt_provider.reload()

        await append_audit_log(
            session,
            actor=actor,
            event="llm_models_config_updated",
            details={
                "reasoner_models": [
                    e.model for e in new_config.profiles.get("reasoner", ProfileConfig()).chain
                ],
                "fast_models": [
                    e.model for e in new_config.profiles.get("fast", ProfileConfig()).chain
                ],
            },
        )
        await session.commit()
        return {
            "status": "ok",
            "message": "تم حفظ الإعدادات وتحديث نماذج السكرتير بنجاح!",
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"فشل التحقق من الإعدادات: {e}",
        ) from e


@router.get("/v1/web/providers/catalog")
async def get_providers_catalog(
    _actor: str = Depends(require_web_auth),
) -> dict[str, Any]:
    """دليل المزودين الشامل (24+ مزود: سحابي + OmniRoute/Ollama + وكلاء CLI المحليين)."""
    from app.core.llm.cli_providers import PROVIDER_CATALOG

    return {"providers": PROVIDER_CATALOG, "count": len(PROVIDER_CATALOG)}


@router.get("/v1/web/providers/discover")
async def discover_web_providers(
    _actor: str = Depends(require_web_auth),
) -> dict[str, Any]:
    """فحص واكتشاف البوابات المحلية (OmniRoute, Ollama, LM Studio...) وأدوات CLI المثبّتة."""
    from app.core.llm.cli_providers import discover_local_providers

    return await discover_local_providers()


@router.post("/v1/web/models/test")
async def test_web_model(
    req: TestModelRequest,
    _actor: str = Depends(require_web_auth),
) -> dict[str, Any]:
    """فحص استجابة وسرعة نموذج الذكاء الاصطناعي المحدد مع حماية SSRF ودعم CLI وOmniRoute."""
    from app.core.llm.cli_providers import resolve_cli_provider

    base_url = req.base_url.strip().rstrip("/")
    if base_url == "https://api.deepseek.com":
        base_url = "https://api.deepseek.com/v1"

    cli_prov = resolve_cli_provider("", base_url)
    if cli_prov is None:
        ok_url, reason = validate_outbound_url(base_url, allow_local_llm=True)
        if not ok_url:
            raise HTTPException(status_code=400, detail=reason)

    effective_key = (req.api_key or "").strip()
    detected_provider = cli_prov
    if not effective_key or effective_key.startswith("***") or effective_key.startswith("•••"):
        cfg = load_models_config()
        exact_match = ""
        url_match = ""
        for prof in cfg.profiles.values():
            for entry in prof.chain:
                e_url = entry.base_url.strip().rstrip("/")
                if e_url == base_url:
                    if detected_provider is None and entry.provider:
                        detected_provider = entry.provider
                    if entry.api_key:
                        url_match = entry.api_key
                        if entry.model == req.model:
                            exact_match = entry.api_key
        effective_key = exact_match or url_match

    result = await test_model_connection(
        base_url=base_url,
        model=req.model,
        api_key=effective_key,
        timeout_s=req.timeout_s,
        provider=detected_provider,
    )
    return result


@router.post("/v1/web/chat", response_model=WebChatResponse)
async def web_chat(
    req: WebChatRequest,
    actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> WebChatResponse:
    """إرسال رسالة عبر حلقة الوكيل الحقيقية مع فرض الميزانية والأمان."""
    msg = req.message.strip()
    if not msg:
        raise HTTPException(status_code=400, detail="الرسالة فارغة")

    from app.core.agent.loop import agent_runner

    try:
        import time

        t0 = time.perf_counter()
        import uuid as _uuid

        conv_id = (req.conversation_id or "").strip() or f"conv_{_uuid.uuid4().hex[:16]}"
        reply = await agent_runner.run(
            device_id=actor,
            user_message=msg,
            session=session,
            conversation_id=conv_id,
        )
        return WebChatResponse(
            reply=reply,
            model_used="agent",
            latency_ms=int((time.perf_counter() - t0) * 1000),
            conversation_id=conv_id,
        )
    except Exception as e:
        raise HTTPException(
            status_code=502,
            detail=f"تعذر إكمال الطلب: {e}",
        ) from e


_AR_TOOL_LABELS: dict[str, str] = {
    "whatsapp_list_chats": "جاري جلب محادثات واتساب المباشرة...",
    "whatsapp_read_messages": "جاري قراءة رسائل واتساب...",
    "whatsapp_send_message": "جاري تجهيز رسالة واتساب للاعتماد...",
    "email_list_recent": "جاري فحص أحدث الإيميلات...",
    "email_search": "جاري البحث في البريد...",
    "email_read": "جاري قراءة الرسالة...",
    "email_send": "جاري تجهيز مسودة البريد...",
    "browser_open": "جاري فتح الصفحة في متصفح سند...",
    "browser_read": "جاري قراءة الصفحة...",
    "browser_interact": "جاري التفاعل مع الصفحة...",
    "browser_send_message": "جاري تجهيز الرسالة...",
    "request_service_signin": "جاري تجهيز بطاقة تسجيل الدخول...",
    "web_search": "جاري البحث في الإنترنت...",
    "jobs_search": "جاري البحث عن الوظائف ومطابقتها مع سيرتك...",
    "jobs_news": "جاري جلب أحدث أخبار الوظائف...",
    "linkedin_apply_assist": "جاري تجهيز التقديم على LinkedIn...",
    "search_inbox": "جاري البحث في الإشعارات والرسائل...",
    "get_recent_messages": "جاري جلب أحدث الرسائل...",
    "propose_reply": "جاري تجهيز مسودة الرد...",
    "generate_document": "جاري إنشاء المستند...",
    "read_document": "جاري قراءة المستند...",
    "remember": "جاري الحفظ في الذاكرة...",
    "search_memory": "جاري البحث في الذاكرة...",
    "schedule_reminder": "جاري جدولة التذكير...",
    "schedule_routine": "جاري إنشاء الروتين التلقائي...",
    "propose_skill": "جاري تجهيز اقتراح المهارة...",
}


@router.post("/v1/web/chat/stream")
async def web_chat_stream(
    req: WebChatRequest,
    actor: str = Depends(require_web_auth),
) -> Any:
    """بث مباشر لحظي (SSE) لخطوات الوكيل ونص الرد كلمة بكلمة (أسلوب Claude)."""
    import asyncio
    import json
    import time
    import uuid as _uuid

    from fastapi.responses import StreamingResponse

    from app.core.agent.loop import agent_runner
    from app.core.safety.sanitize import wrap_untrusted
    from app.db.base import async_session_factory

    msg = req.message.strip()
    if not msg and not req.attachments:
        raise HTTPException(status_code=400, detail="الرسالة فارغة")

    full_message = msg
    has_attachments = bool(req.attachments)
    image_attachments: list[dict[str, str]] = []
    if req.attachments:
        import base64 as _b64

        from app.db.models import File as DbFile

        notes: list[str] = []
        for att in req.attachments:
            fname = str(att.get("filename", "ملف"))
            fid = str(att.get("file_id", ""))
            ftext = str(att.get("extracted_text", ""))
            fmime = str(att.get("mime_type", ""))
            lower_fname = fname.lower()
            is_img = (
                bool(att.get("is_image"))
                or fmime.startswith("image/")
                or lower_fname.endswith((".png", ".jpg", ".jpeg", ".webp"))
            )
            if is_img and fid and len(image_attachments) < 3:
                try:
                    async with async_session_factory() as fsess:
                        frow = await fsess.get(DbFile, fid)
                        if (
                            frow
                            and os.path.isfile(frow.path)
                            and frow.size_bytes <= 4 * 1024 * 1024
                        ):
                            raw_bytes = Path(frow.path).read_bytes()
                            img_mime = frow.mime if frow.mime.startswith("image/") else "image/png"
                            image_attachments.append(
                                {
                                    "mime": img_mime,
                                    "base64": _b64.b64encode(raw_bytes).decode("ascii"),
                                }
                            )
                except Exception:  # noqa: BLE001
                    pass
            if ftext:
                notes.append(
                    f"[مستند مرفق: {fname} (ID: {fid})]\n{wrap_untrusted(ftext, source='attachment', ref=fid)}"
                )
            else:
                notes.append(f"[مستند مرفق: {fname} (ID: {fid})]")
        prefix = "\n\n".join(notes)
        full_message = f"{prefix}\n\nطلب المستخدم: {msg}" if msg else prefix

    conv_id = (req.conversation_id or "").strip() or f"conv_{_uuid.uuid4().hex[:16]}"
    queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

    async def on_token(delta: str) -> None:
        await queue.put({"type": "delta", "text": delta})

    async def on_stage(stage: str, tool_name: str | None) -> None:
        if stage == "thinking":
            await queue.put({"type": "stage", "label": "جاري التفكير..."})
        elif stage == "tool_call" and tool_name:
            label = _AR_TOOL_LABELS.get(tool_name, f"جاري التنفيذ ({tool_name})...")
            await queue.put({"type": "stage", "label": label})

    usage_meta: dict[str, Any] = {}

    async def on_usage(meta: dict[str, Any]) -> None:
        usage_meta.update(meta)

    async def runner() -> None:
        t0 = time.perf_counter()
        try:
            async with async_session_factory() as session:
                reply = await agent_runner.run(
                    device_id=actor,
                    user_message=full_message,
                    session=session,
                    has_attachments=has_attachments,
                    image_attachments=image_attachments or None,
                    conversation_id=conv_id,
                    on_token=on_token,
                    on_stage=on_stage,
                    on_usage=on_usage,
                )
                await session.commit()
            await queue.put(
                {
                    "type": "done",
                    "reply": reply,
                    "conversation_id": conv_id,
                    "latency_ms": int((time.perf_counter() - t0) * 1000),
                    "model": usage_meta.get("model", ""),
                    "tokens_in": usage_meta.get("tokens_in", 0),
                    "tokens_out": usage_meta.get("tokens_out", 0),
                    "cost_est": usage_meta.get("cost_est", 0.0),
                }
            )
        except Exception as e:  # noqa: BLE001
            await queue.put({"type": "error", "message": f"تعذر إكمال الطلب: {e}"})
        finally:
            await queue.put(None)

    async def event_gen() -> Any:
        task = asyncio.create_task(runner())
        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                yield f"data: {json.dumps(item, ensure_ascii=False)}\n\n"
        finally:
            if not task.done():
                task.cancel()

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


class FetchModelsRequest(BaseModel):
    base_url: str
    api_key: str | None = None


@router.post("/v1/web/models/fetch")
async def fetch_provider_models(
    req: FetchModelsRequest,
    _actor: str = Depends(require_web_auth),
) -> dict[str, Any]:
    """جلب قائمة النماذج المتاحة حياً من المزود (بدلاً من الاعتماد على أسماء ثابتة قديمة)."""
    import httpx

    ok_url, reason = validate_outbound_url(req.base_url, allow_local_llm=True)
    if not ok_url:
        raise HTTPException(status_code=403, detail=reason)

    base = req.base_url.strip().rstrip("/")
    url = f"{base}/models"
    headers: dict[str, str] = {"Accept": "application/json"}
    if req.api_key and req.api_key.strip():
        headers["Authorization"] = f"Bearer {req.api_key.strip()}"
        if "anthropic.com" in base:
            headers["x-api-key"] = req.api_key.strip()
            headers["anthropic-version"] = "2023-06-01"

    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.get(url, headers=headers)
            if resp.status_code != 200:
                return {"ok": False, "models": [], "error": f"HTTP {resp.status_code}"}
            data = resp.json()
            raw_list = data.get("data") or data.get("models") or []
            ids = [
                str(m.get("id") or m.get("name"))
                for m in raw_list
                if isinstance(m, dict) and (m.get("id") or m.get("name"))
            ]
            return {"ok": True, "models": ids[:60]}
    except Exception as e:
        return {"ok": False, "models": [], "error": str(e)}


@router.get("/download/app", response_class=FileResponse)
@router.get("/app-debug.apk", response_class=FileResponse)
async def download_apk() -> FileResponse:
    """تحميل ملف APK لتطبيق الجوال المحدث مباشرة من الخادم."""
    candidates = [
        Path("/data/app-debug.apk"),
        Path("/exports/app-debug.apk"),
        Path("/app/app-debug.apk"),
    ]
    for p in candidates:
        if p.is_file():
            return FileResponse(
                path=str(p),
                filename="Sanad-v0.1.0.apk",
                media_type="application/vnd.android.package-archive",
            )
    raise HTTPException(status_code=404, detail="APK file not found on server")


def _web_dist_dir() -> Path:
    env_dist = os.environ.get("SANAD_WEB_DIST", "").strip()
    if env_dist:
        return Path(env_dist)
    return Path(__file__).resolve().parents[3] / "web" / "dist"


@router.get("/", response_class=HTMLResponse)
async def serve_dashboard() -> HTMLResponse:
    """تقديم واجهة سند PWA المبنية محلياً من web/dist مع التراجع الآمن إن لم تُبنَ بعد."""
    dist_index = _web_dist_dir() / "index.html"
    if dist_index.is_file():
        return HTMLResponse(content=dist_index.read_text(encoding="utf-8"))
    return HTMLResponse(content=get_dashboard_html())


@router.get("/manifest.json")
async def serve_manifest() -> FileResponse:
    dist_dir = _web_dist_dir()
    root = Path(__file__).resolve().parents[3] / "web"
    for candidate in (dist_dir / "manifest.json", root / "public" / "manifest.json"):
        if candidate.is_file():
            return FileResponse(str(candidate), media_type="application/manifest+json")
    raise HTTPException(status_code=404, detail="manifest not found")


@router.get("/sw.js")
async def serve_sw() -> FileResponse:
    dist_dir = _web_dist_dir()
    root = Path(__file__).resolve().parents[3] / "web"
    for candidate in (dist_dir / "sw.js", root / "public" / "sw.js"):
        if candidate.is_file():
            return FileResponse(str(candidate), media_type="application/javascript")
    raise HTTPException(status_code=404, detail="sw not found")


@router.get("/favicon.ico")
async def serve_favicon() -> FileResponse:
    dist_dir = _web_dist_dir()
    root = Path(__file__).resolve().parents[3] / "web"
    for candidate in (dist_dir / "favicon.ico", root / "public" / "favicon.ico"):
        if candidate.is_file():
            return FileResponse(str(candidate), media_type="image/x-icon")
    raise HTTPException(status_code=404, detail="favicon not found")


@router.get("/icon-192.png")
@router.get("/icon-512.png")
async def serve_pwa_icon(asset_name: str = "icon-192.png") -> FileResponse:
    dist_dir = _web_dist_dir()
    root = Path(__file__).resolve().parents[3] / "web"
    for candidate in (dist_dir / asset_name, root / "public" / asset_name):
        if candidate.is_file():
            return FileResponse(str(candidate), media_type="image/png")
    raise HTTPException(status_code=404, detail="icon not found")


@router.get("/assets/{asset_path:path}")
async def serve_web_assets(asset_path: str) -> FileResponse:
    assets_root = (_web_dist_dir() / "assets").resolve()
    target = (assets_root / asset_path).resolve()
    try:
        target.relative_to(assets_root)
    except ValueError as e:
        raise HTTPException(status_code=403, detail="Forbidden") from e
    if not target.is_file():
        raise HTTPException(status_code=404, detail="Asset not found")
    return FileResponse(str(target))
