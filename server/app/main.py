"""نقطة الدخول الرئيسية لنواة سند الموحدة (FastAPI + طابور المهام الدائم + المجدول المدمج)."""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from starlette.requests import Request
from starlette.responses import Response

from app.api.audio import router as audio_router
from app.api.auth import router as auth_router
from app.api.briefings import router as briefings_router
from app.api.browser import router as browser_router
from app.api.channels import router as channels_router
from app.api.contacts import router as contacts_router
from app.api.conversations import router as conversations_router
from app.api.email_accounts import router as email_accounts_router
from app.api.files import router as files_router
from app.api.health import router as health_router
from app.api.ingest import router as ingest_router
from app.api.integrations import router as integrations_router
from app.api.jobs import router as jobs_router
from app.api.knowledge import router as knowledge_router
from app.api.mcp import router as mcp_router
from app.api.oauth_connect import router as oauth_router
from app.api.pairing import router as pairing_router
from app.api.policies import router as policies_router
from app.api.security import router as security_router
from app.api.setup import router as setup_router
from app.api.workspace import router as workspace_router
from app.api.ws import router as ws_router
from app.config import settings
from app.core.agent.loop import agent_runner
from app.core.audio.stt import stt_provider
from app.core.browser.service import browser_service
from app.core.channels.whatsapp_bridge import whatsapp_bridge
from app.core.queue.manager import task_queue
from app.core.safety.logging_filter import configure_logging, logger
from app.core.ws.dispatcher import dispatcher
from app.db.base import init_db
from app.version import APP_VERSION
from app.web.router import router as web_router


def _start_embedded_scheduler() -> Any:
    """تشغيل المجدول الخلفي داخل نفس العملية الموحدة لتفادي أقفال SQLite وفجوة تسليم WS."""
    from apscheduler.schedulers.asyncio import AsyncIOScheduler  # type: ignore[import-untyped]

    from app.workers.jobs_dispatcher import process_due_jobs
    from app.workers.retention import run_retention_cleanup
    from app.workers.run import (
        job_evening_briefing,
        job_morning_briefing,
        job_verify_audit_log,
    )

    scheduler = AsyncIOScheduler(timezone=settings.timezone)
    scheduler.add_job(
        job_verify_audit_log,
        "interval",
        hours=6,
        id="audit_verification",
        coalesce=True,
        misfire_grace_time=300,
    )
    scheduler.add_job(
        run_retention_cleanup,
        "cron",
        hour=3,
        minute=30,
        id="daily_retention_cleanup",
        coalesce=True,
        misfire_grace_time=600,
    )
    scheduler.add_job(
        job_morning_briefing,
        "cron",
        hour=7,
        minute=30,
        id="morning_briefing",
        coalesce=True,
        misfire_grace_time=600,
    )
    scheduler.add_job(
        job_evening_briefing,
        "cron",
        hour=21,
        minute=0,
        id="evening_briefing",
        coalesce=True,
        misfire_grace_time=600,
    )
    scheduler.add_job(
        process_due_jobs,
        "interval",
        seconds=30,
        id="dispatch_due_jobs",
        coalesce=True,
        misfire_grace_time=15,
    )
    scheduler.start()
    logger.info("embedded_worker_scheduler_started")
    return scheduler


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """تهيئة نواة سند الموحدة عند البدء وإغلاق الموارد بنظافة عند التوقف."""
    configure_logging(settings.log_level)
    logger.info(
        "sanad_core_startup",
        env=settings.app_env,
        tz=settings.timezone,
        embedded_worker=settings.embedded_worker,
    )

    if settings.auto_init_db:
        await init_db()

    dispatcher.start()
    task_queue.set_executor(agent_runner.execute_queued_task)
    await task_queue.start()

    scheduler = None
    if settings.embedded_worker:
        scheduler = _start_embedded_scheduler()

    # تشغيل جسر واتساب المباشر تلقائياً فقط إذا كان مفعّلاً مسبقاً (بدون استهلاك RAM عند التعطيل)
    asyncio.create_task(whatsapp_bridge.auto_start_if_enabled())

    try:
        yield
    finally:
        if scheduler is not None:
            scheduler.shutdown(wait=False)
        await task_queue.stop()
        dispatcher.stop()
        await whatsapp_bridge.stop_process()
        await browser_service.stop()
        await agent_runner.llm.aclose()
        await stt_provider.aclose()
        logger.info("sanad_core_shutdown")


def create_app() -> FastAPI:
    """مصنع تطبيق FastAPI لنواة سند الموحدة."""
    app = FastAPI(
        title="Sanad AI Assistant Core API",
        version=APP_VERSION,
        description="النواة الموحدة للمساعد الشخصي الذكي ذاتي الاستضافة (سند)",
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def security_headers_middleware(request: Request, call_next: Any) -> Response:
        response: Response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy",
            "geolocation=(), payment=(), usb=(), microphone=(self), camera=(self)",
        )
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: https:; "
            "font-src 'self' data:; connect-src 'self' ws: wss:; "
            "frame-ancestors 'none'; base-uri 'self'",
        )
        if (
            request.url.scheme == "https"
            or request.headers.get("x-forwarded-proto", "").lower() == "https"
        ):
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response

    app.include_router(health_router)
    app.include_router(pairing_router)
    app.include_router(auth_router)
    app.include_router(ws_router)
    app.include_router(ingest_router)
    app.include_router(contacts_router)
    app.include_router(policies_router)
    app.include_router(security_router)
    app.include_router(workspace_router)
    app.include_router(conversations_router)
    app.include_router(email_accounts_router)
    app.include_router(jobs_router)
    app.include_router(oauth_router)
    app.include_router(browser_router)
    app.include_router(channels_router)
    app.include_router(integrations_router)
    app.include_router(knowledge_router)
    app.include_router(mcp_router)
    app.include_router(setup_router)
    app.include_router(briefings_router)
    app.include_router(audio_router)
    app.include_router(files_router)
    app.include_router(web_router)

    return app


app = create_app()
