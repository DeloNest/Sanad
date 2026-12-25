"""نقاط نهاية متصفح سند الخاص (التحكم، القائمة المسموحة، لقطة البث، شجرة الوصولية، والتسجيل)."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.security import require_web_auth
from app.core.browser.service import browser_service
from app.db.base import get_db_session
from app.db.models import BrowserAuditStep

router = APIRouter(prefix="/v1/browser", tags=["browser"])


class NavigateRequest(BaseModel):
    url: str = Field(..., min_length=4, max_length=2000)


class AllowlistRequest(BaseModel):
    domains: list[str]


class TakeoverRequest(BaseModel):
    enabled: bool
    record_skill: bool = False


class HumanInputRequest(BaseModel):
    action: str
    params: dict[str, Any] = Field(default_factory=dict)


class LiveInteractRequest(BaseModel):
    action: str
    x_ratio: float | None = Field(default=None, ge=0.0, le=1.0)
    y_ratio: float | None = Field(default=None, ge=0.0, le=1.0)
    text: str | None = Field(default=None, max_length=2000)
    key: str | None = Field(default=None, max_length=32)
    delta_y: int = Field(default=420, ge=-2400, le=2400)
    url: str | None = Field(default=None, max_length=2000)


@router.get("/status")
async def browser_status(
    _actor: str = Depends(require_web_auth),
) -> dict[str, Any]:
    diag = browser_service.get_runtime_diagnostics()
    return {
        "running": browser_service.is_running,
        "human_control": browser_service.human_control,
        "recording": browser_service.recording,
        "recorded_steps_count": len(browser_service.recorded_steps),
        "allowlist": browser_service.allowlist,
        "playwright_installed": diag["playwright_installed"],
        "ws_endpoint": diag["ws_endpoint"],
        "has_saved_state": diag["has_saved_state"],
    }


@router.post("/start")
async def start_browser(_actor: str = Depends(require_web_auth)) -> dict[str, Any]:
    try:
        return await browser_service.start()
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e)) from e


@router.post("/stop")
async def stop_browser(_actor: str = Depends(require_web_auth)) -> dict[str, bool]:
    await browser_service.stop()
    return {"ok": True}


@router.post("/save-state")
async def save_browser_state(_actor: str = Depends(require_web_auth)) -> dict[str, bool]:
    saved = await browser_service.save_session_state()
    return {"ok": saved}


@router.get("/services")
async def list_browser_services(_actor: str = Depends(require_web_auth)) -> list[dict[str, Any]]:
    """قائمة الخدمات الرسمية (Google / Microsoft / WhatsApp / Telegram / LinkedIn / Adobe...) وحالة تسجيل الدخول."""
    return browser_service.list_services_status()


@router.post("/services/{service_id}/signin")
async def start_service_signin(
    service_id: str,
    _actor: str = Depends(require_web_auth),
) -> dict[str, Any]:
    """بدء تسجيل الدخول الرسمي للخدمة بمتصفح سند الدائم."""
    try:
        return await browser_service.open_service_signin(service_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e)) from e


@router.post("/services/{service_id}/complete")
async def complete_service_signin(
    service_id: str,
    _actor: str = Depends(require_web_auth),
) -> dict[str, Any]:
    """تأكيد وحفظ جلسة تسجيل الدخول بعد إكمال المستخدم."""
    return await browser_service.complete_service_signin(service_id)


@router.delete("/services/{service_id}")
async def disconnect_browser_service(
    service_id: str,
    _actor: str = Depends(require_web_auth),
) -> dict[str, Any]:
    return await browser_service.disconnect_service(service_id)


@router.post("/navigate")
async def navigate_browser(
    req: NavigateRequest,
    _actor: str = Depends(require_web_auth),
) -> dict[str, Any]:
    try:
        return await browser_service.navigate(
            req.url, actor="human_takeover" if browser_service.human_control else "agent"
        )
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e)) from e


@router.post("/allowlist")
async def set_browser_allowlist(
    req: AllowlistRequest,
    _actor: str = Depends(require_web_auth),
) -> dict[str, Any]:
    browser_service.allowlist = [d.strip().lower() for d in req.domains if d.strip()]
    return {"ok": True, "allowlist": browser_service.allowlist}


@router.post("/takeover")
async def set_human_takeover(
    req: TakeoverRequest,
    _actor: str = Depends(require_web_auth),
) -> dict[str, Any]:
    browser_service.human_control = req.enabled
    browser_service.recording = req.enabled and req.record_skill
    if browser_service.recording:
        browser_service.recorded_steps.clear()
    return {
        "human_control": browser_service.human_control,
        "recording": browser_service.recording,
        "recorded_steps": list(browser_service.recorded_steps),
    }


@router.post("/input")
async def send_human_input(
    req: HumanInputRequest,
    _actor: str = Depends(require_web_auth),
) -> dict[str, Any]:
    try:
        return await browser_service.human_action(req.action, req.params)
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.get("/frame")
async def get_browser_frame(_actor: str = Depends(require_web_auth)) -> dict[str, Any]:
    return await browser_service.current_frame_payload()


@router.post("/live-interact")
async def live_interact_browser(
    req: LiveInteractRequest,
    _actor: str = Depends(require_web_auth),
) -> dict[str, Any]:
    """التفاعل الحي داخل المتصفح المصغّر المدمج في المحادثة."""
    try:
        return await browser_service.live_interact(
            action=req.action,
            x_ratio=req.x_ratio,
            y_ratio=req.y_ratio,
            text=req.text,
            key=req.key,
            delta_y=req.delta_y,
            url=req.url,
        )
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e)) from e


@router.get("/accessibility")
async def get_browser_accessibility(_actor: str = Depends(require_web_auth)) -> dict[str, Any]:
    return await browser_service.get_accessibility_snapshot()


@router.get("/audit")
async def list_browser_audit(
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    res = await session.execute(
        select(BrowserAuditStep).order_by(BrowserAuditStep.id.desc()).limit(50)
    )
    return [
        {
            "id": r.id,
            "actor": r.actor,
            "action": r.action,
            "url": r.url,
            "detail": r.detail,
            "ts": r.ts,
        }
        for r in res.scalars().all()
    ]
