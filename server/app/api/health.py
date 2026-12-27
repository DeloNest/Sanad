"""نقاط فحص الحياة والجاهزية للنظام (Liveness & Readiness Probes)."""

import os
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.security import require_web_auth
from app.db.base import get_db_session

router = APIRouter(tags=["health"])


APP_VERSION = "3.3.0"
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
                "platform": sys.platform,
                "can_direct_update": sys.platform == "win32",
                "release_notes": str(data.get("body") or "")[:600],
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
            "platform": sys.platform,
            "can_direct_update": sys.platform == "win32",
            "error": str(e),
        }


@router.post("/v1/system/update-windows")
async def apply_windows_update(
    variant: str = "desktop",
    _actor: str = Depends(require_web_auth),
) -> dict[str, object]:
    """تنزيل وتشغيل مثبّت التحديث مباشرة على نظام ويندوز."""
    if sys.platform != "win32":
        raise HTTPException(
            status_code=400, detail="التحديث المباشر متاح لنسخة ويندوز فقط؛ استخدم Docker أو .deb."
        )

    info = await check_for_updates()
    raw_assets = info.get("assets")
    assets = raw_assets if isinstance(raw_assets, list) else []
    prefix = "SanadDesktopSetup-" if variant == "desktop" else "SanadServerSetup-"
    target_url = ""
    target_name = ""
    for a in assets:
        if isinstance(a, dict) and str(a.get("name", "")).startswith(prefix):
            target_url = str(a.get("download_url", ""))
            target_name = str(a.get("name", ""))
            break

    if not target_url:
        raise HTTPException(
            status_code=404, detail=f"لم يتم العثور على ملف التحديث ({prefix}*.exe) في آخر إصدار."
        )

    dest = Path(tempfile.gettempdir()) / target_name
    async with (
        httpx.AsyncClient(timeout=120.0, follow_redirects=True) as client,
        client.stream("GET", target_url) as resp,
    ):
        if resp.status_code != 200:
            raise HTTPException(status_code=502, detail=f"فشل تنزيل التحديث ({resp.status_code})")
        with dest.open("wb") as f:
            async for chunk in resp.aiter_bytes(chunk_size=65536):
                f.write(chunk)

    subprocess.Popen(
        [str(dest), "/SILENT", "/CLOSEAPPLICATIONS", "/RESTARTAPPLICATIONS"],
        creationflags=getattr(subprocess, "DETACHED_PROCESS", 0)
        | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
        close_fds=True,
    )
    return {
        "status": "launching",
        "version": info.get("latest_version"),
        "installer": target_name,
        "message": "تم تنزيل التحديث وبدأ التثبيت التلقائي الآن.",
    }


@router.get("/v1/system/backup")
async def download_system_backup(
    _actor: str = Depends(require_web_auth),
) -> Any:
    """تصدير نسخة احتياطية متسقة (SQLite online backup + models.yaml) بصيغة ZIP بنقرة واحدة."""
    import io
    import sqlite3
    import zipfile

    from fastapi.responses import Response

    from app.config import settings
    from app.core.llm.profiles import _persistent_data_models_path

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        # 1. نسخ احتياطي آمن لقاعدة البيانات أثناء عمل WAL باستخدام sqlite3.backup
        db_url = settings.database_url
        if ":///" in db_url:
            db_file = Path(db_url.split(":///", 1)[1])
            if db_file.is_file():
                tmp_db = Path(tempfile.gettempdir()) / f"sanad_bkp_{os.getpid()}.db"
                try:
                    src = sqlite3.connect(str(db_file))
                    dst = sqlite3.connect(str(tmp_db))
                    try:
                        src.backup(dst)
                    finally:
                        dst.close()
                        src.close()
                    zf.write(tmp_db, arcname="sanad.db")
                finally:
                    tmp_db.unlink(missing_ok=True)

        # 2. إعدادات النماذج (بدون الأسرار الخام؛ للمراجعة أو الاستعادة على نفس الخادم)
        models_path = _persistent_data_models_path()
        if models_path and models_path.is_file():
            zf.write(models_path, arcname="models.yaml")

        # 3. بيانات النسخة الاحتياطية الوصفية
        meta = {
            "app": "Sanad",
            "version": APP_VERSION,
            "created_at": datetime.now(UTC).isoformat(),
        }
        import json

        zf.writestr("backup_meta.json", json.dumps(meta, ensure_ascii=False, indent=2))

    stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="sanad-backup-{stamp}.zip"'},
    )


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
