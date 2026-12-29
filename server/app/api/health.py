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
from app.version import APP_VERSION as APP_VERSION

router = APIRouter(tags=["health"])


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


@router.get("/v1/system/doctor")
async def system_doctor(
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """فحص شامل لسلامة جميع مكونات سند (System Doctor) مع توصيات إصلاح مباشرة."""
    from sqlalchemy import func, select

    from app.core.channels.whatsapp_bridge import load_whatsapp_config, whatsapp_bridge
    from app.core.llm.cli_providers import discover_local_providers, resolve_cli_provider
    from app.core.llm.profiles import load_models_config
    from app.db.models import Device, Job, Setting

    checks: list[dict[str, Any]] = []

    # 1. قاعدة البيانات
    try:
        await session.execute(text("SELECT 1;"))
        checks.append(
            {
                "id": "database",
                "name": "قاعدة البيانات (SQLite WAL)",
                "status": "ok",
                "detail": "متصلة وتعمل بوضع WAL السريع.",
                "action_tab": None,
            }
        )
    except Exception as exc:
        checks.append(
            {
                "id": "database",
                "name": "قاعدة البيانات",
                "status": "error",
                "detail": f"خطأ في الاتصال: {type(exc).__name__}",
                "action_tab": None,
            }
        )

    # 2. نماذج الذكاء الاصطناعي
    try:
        cfg = load_models_config()
        r_prof = cfg.profiles.get("reasoner")
        r_chain = r_prof.chain if r_prof is not None else []
        ready_entries = [
            e
            for e in r_chain
            if e.api_key
            or e.provider == "ollama"
            or resolve_cli_provider(e.provider, e.base_url) is not None
            or "localhost" in e.base_url
            or "127.0.0.1" in e.base_url
            or "host.docker.internal" in e.base_url
        ]
        if ready_entries:
            checks.append(
                {
                    "id": "llm",
                    "name": "محرك الذكاء الاصطناعي",
                    "status": "ok",
                    "detail": f"{len(ready_entries)} نموذج مهيّأ في السلسلة الرئيسية ({ready_entries[0].model}).",
                    "action_tab": "settings:models",
                }
            )
        else:
            checks.append(
                {
                    "id": "llm",
                    "name": "محرك الذكاء الاصطناعي",
                    "status": "error",
                    "detail": "لم يتم تهيئة أي نموذج أو بوابة محلية بعد.",
                    "action_tab": "settings:models",
                }
            )
    except Exception as exc:
        checks.append(
            {
                "id": "llm",
                "name": "محرك الذكاء الاصطناعي",
                "status": "error",
                "detail": str(exc),
                "action_tab": "settings:models",
            }
        )

    # 3. البوابات المحلية ووكلاء CLI (OmniRoute / Ollama / Claude Code / OpenCode)
    try:
        disc = await discover_local_providers()
        det = int(disc.get("detected_count", 0))
        names = [g["name"] for g in disc.get("gateways", []) if g.get("available")] + [
            c["name"] for c in disc.get("clis", []) if c.get("available")
        ]
        checks.append(
            {
                "id": "local_providers",
                "name": "البوابات المحلية ووكلاء CLI (OmniRoute / T3)",
                "status": "ok" if det > 0 else "warn",
                "detail": f"تم اكتشاف {det}: {', '.join(names[:4])}"
                if det > 0
                else "لم يُكتشف OmniRoute أو Ollama أو أدوات CLI محلية حالياً (اختياري).",
                "action_tab": "settings:models",
            }
        )
    except Exception:
        pass

    # 4. جسر واتساب المباشر
    try:
        wa_cfg = await load_whatsapp_config(session)
        wa_live = (
            await whatsapp_bridge.get_status(auto_start=False)
            if wa_cfg.get("enabled")
            else {"connected": False}
        )
        if wa_live.get("connected"):
            checks.append(
                {
                    "id": "whatsapp",
                    "name": "جسر واتساب المباشر (Baileys)",
                    "status": "ok",
                    "detail": f"متصل حياً ({wa_live.get('chats_count', 0)} محادثة مفهرسة).",
                    "action_tab": "accounts",
                }
            )
        elif wa_cfg.get("enabled"):
            checks.append(
                {
                    "id": "whatsapp",
                    "name": "جسر واتساب المباشر (Baileys)",
                    "status": "warn",
                    "detail": "مفعّل لكنه بانتظار مسح رمز QR من صفحة الحسابات والخدمات.",
                    "action_tab": "accounts",
                }
            )
        else:
            checks.append(
                {
                    "id": "whatsapp",
                    "name": "جسر واتساب المباشر (Baileys)",
                    "status": "warn",
                    "detail": "غير مفعّل بعد — يمكنك تفعيله بدون متصفح من صفحة الحسابات.",
                    "action_tab": "accounts",
                }
            )
    except Exception as exc:
        checks.append(
            {
                "id": "whatsapp",
                "name": "جسر واتساب المباشر",
                "status": "warn",
                "detail": str(exc),
                "action_tab": "accounts",
            }
        )

    # 5. خدمات البريد والتقويم (OAuth2 / IMAP)
    try:
        g_row = await session.scalar(select(Setting).where(Setting.key == "oauth_meta_google"))
        m_row = await session.scalar(select(Setting).where(Setting.key == "oauth_meta_microsoft"))
        imap_row = await session.scalar(select(Setting).where(Setting.key == "email_accounts"))
        connected_mail: list[str] = []
        import json as _json

        if g_row and _json.loads(g_row.value_json or "{}").get("connected"):
            connected_mail.append("Google OAuth2")
        if m_row and _json.loads(m_row.value_json or "{}").get("connected"):
            connected_mail.append("Microsoft OAuth2")
        if imap_row:
            accs = _json.loads(imap_row.value_json or "[]")
            if isinstance(accs, list) and accs:
                connected_mail.append(f"IMAP ({len(accs)})")
        checks.append(
            {
                "id": "email_calendar",
                "name": "البريد والتقويم (Google / Microsoft / IMAP)",
                "status": "ok" if connected_mail else "warn",
                "detail": f"متصل: {', '.join(connected_mail)}"
                if connected_mail
                else "لا يوجد حساب بريد أو تقويم مربوط بعد.",
                "action_tab": "accounts",
            }
        )
    except Exception:
        pass

    # 6. أجهزة Android المقترنة والروتينات
    try:
        dev_cnt = int(
            (await session.scalar(select(func.count(Device.id)).where(Device.revoked_at.is_(None))))
            or 0
        )
        routine_cnt = int(
            (
                await session.scalar(
                    select(func.count(Job.id)).where(Job.kind == "routine", Job.status == "PENDING")
                )
            )
            or 0
        )
        checks.append(
            {
                "id": "devices",
                "name": "أجهزة العميل المقترنة (Android)",
                "status": "ok" if dev_cnt > 0 else "warn",
                "detail": f"{dev_cnt} جهاز نشط · {routine_cnt} روتين تلقائي مجدول.",
                "action_tab": "settings:devices",
            }
        )
    except Exception:
        pass

    errors = sum(1 for c in checks if c["status"] == "error")
    warns = sum(1 for c in checks if c["status"] == "warn")
    overall = "error" if errors > 0 else ("warn" if warns > 0 else "ok")
    return {
        "version": APP_VERSION,
        "overall": overall,
        "errors": errors,
        "warnings": warns,
        "checked_at": datetime.now(UTC).isoformat(),
        "checks": checks,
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
