"""نقاط فحص الحياة والجاهزية للنظام (Liveness & Readiness Probes)."""

from datetime import UTC, datetime

import httpx
from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import get_db_session

router = APIRouter(tags=["health"])


APP_VERSION = "2.2.0"
GITHUB_REPO = "DeloNest/Sanad"


@router.get("/healthz", status_code=status.HTTP_200_OK)
async def healthz() -> dict[str, str]:
    """فحص استجابة العملية الحية (Liveness probe) بدون تسريب أي بيانات (R-13)."""
    return {
        "status": "ok",
        "version": APP_VERSION,
        "ts": datetime.now(UTC).isoformat(),
    }


@router.get("/v1/system/update-check")
async def check_for_updates() -> dict[str, object]:
    """التحقق من أحدث إصدار رسمي لسند على GitHub (للويندوز، لينكس، Docker، وأندرويد)."""
    api_url = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(api_url, headers={"Accept": "application/vnd.github+json"})
            if resp.status_code != 200:
                return {
                    "current_version": APP_VERSION,
                    "update_available": False,
                    "error": f"GitHub API returned {resp.status_code}",
                }
            data = resp.json()
            latest_tag = str(data.get("tag_name", "")).lstrip("v")
            return {
                "current_version": APP_VERSION,
                "latest_version": latest_tag,
                "update_available": bool(latest_tag and latest_tag != APP_VERSION),
                "release_url": data.get("html_url", f"https://github.com/{GITHUB_REPO}/releases"),
                "assets": [
                    {"name": a.get("name"), "download_url": a.get("browser_download_url")}
                    for a in data.get("assets", [])
                ],
            }
    except Exception as e:
        return {
            "current_version": APP_VERSION,
            "update_available": False,
            "error": str(e),
        }


@router.get("/readyz")
async def readyz(
    session: AsyncSession = Depends(get_db_session),
) -> JSONResponse:
    """فحص جاهزية الخادم وقاعدة البيانات للتشغيل (Readiness probe)."""
    try:
        # فحص اتصال SQLite والـ WAL
        result = await session.execute(text("SELECT 1;"))
        val = result.scalar()
        if val != 1:
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"status": "not_ready", "error": "Database returned unexpected value"},
            )

        # فحص توفر الجداول الأساسية
        check_table = await session.execute(text("SELECT COUNT(*) FROM devices;"))
        _ = check_table.scalar()

        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "status": "ready",
                "database": "connected",
                "ts": datetime.now(UTC).isoformat(),
            },
        )
    except Exception as exc:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "not_ready",
                "error": f"Database check failed: {type(exc).__name__}",
            },
        )
