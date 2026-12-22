"""نقاط نهاية إدارة الإضافات وربط التطبيقات الخارجية (Google، Microsoft، WhatsApp، Telegram، Email، LinkedIn، Notion، GitHub، MCP)."""

import json
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.security import require_web_auth
from app.core.audit import append_audit_log
from app.core.safety.sandbox import SecretVault
from app.db.base import get_db_session
from app.db.models import Setting

router = APIRouter(prefix="/v1/integrations", tags=["integrations"])

INTEGRATIONS_SETTINGS_KEY = "sanad_integrations_v2"

INTEGRATION_CATALOG: list[dict[str, Any]] = [
    {
        "id": "google_workspace",
        "name": "Google Workspace",
        "subtitle": "Gmail · تقويم Google · Google Drive",
        "category": "productivity",
        "fields": [
            {
                "key": "account_email",
                "label": "البريد الإلكتروني",
                "secret": False,
                "placeholder": "name@gmail.com",
            },
            {
                "key": "client_id",
                "label": "OAuth Client ID",
                "secret": False,
                "placeholder": "xxxx.apps.googleusercontent.com",
            },
            {
                "key": "client_secret",
                "label": "OAuth Client Secret",
                "secret": True,
                "placeholder": "GOCSPX-...",
            },
        ],
    },
    {
        "id": "microsoft_365",
        "name": "Microsoft 365",
        "subtitle": "Outlook · تقويم Microsoft · OneDrive",
        "category": "productivity",
        "fields": [
            {
                "key": "account_email",
                "label": "حساب مايكروسوفت",
                "secret": False,
                "placeholder": "name@outlook.com",
            },
            {
                "key": "client_id",
                "label": "Application (Client) ID",
                "secret": False,
                "placeholder": "xxxxxxxx-xxxx-xxxx-xxxx",
            },
            {
                "key": "client_secret",
                "label": "Client Secret",
                "secret": True,
                "placeholder": "••••••••",
            },
        ],
    },
    {
        "id": "whatsapp",
        "name": "واتساب (WhatsApp)",
        "subtitle": "الرد المباشر عبر Android RemoteInput بموافقتك",
        "category": "messaging",
        "fields": [
            {
                "key": "device_label",
                "label": "الجهاز المرتبط",
                "secret": False,
                "placeholder": "جوالي الأساسي (عبر التطبيق)",
            },
        ],
    },
    {
        "id": "telegram",
        "name": "تيليجرام (Telegram)",
        "subtitle": "Connected Business Bot الرسمي (نافذة 24 ساعة)",
        "category": "messaging",
        "fields": [
            {
                "key": "bot_token",
                "label": "Bot Token من BotFather",
                "secret": True,
                "placeholder": "123456:ABC-DEF...",
            },
        ],
    },
    {
        "id": "email_imap",
        "name": "البريد الإلكتروني (IMAP / SMTP)",
        "subtitle": "ربط أي بريد إلكتروني خاص أو عمل",
        "category": "messaging",
        "fields": [
            {
                "key": "email",
                "label": "عنوان البريد",
                "secret": False,
                "placeholder": "you@domain.com",
            },
            {
                "key": "imap_host",
                "label": "خادم IMAP",
                "secret": False,
                "placeholder": "imap.domain.com",
            },
            {
                "key": "smtp_host",
                "label": "خادم SMTP",
                "secret": False,
                "placeholder": "smtp.domain.com",
            },
            {
                "key": "app_password",
                "label": "كلمة مرور التطبيق (App Password)",
                "secret": True,
                "placeholder": "••••••••",
            },
        ],
    },
    {
        "id": "linkedin",
        "name": "LinkedIn",
        "subtitle": "مسودات المنشورات والرسائل والملف المهني بموافقتك",
        "category": "social",
        "fields": [
            {
                "key": "profile_url",
                "label": "رابط الحساب",
                "secret": False,
                "placeholder": "https://linkedin.com/in/username",
            },
            {
                "key": "access_token",
                "label": "Access Token",
                "secret": True,
                "placeholder": "••••••••",
            },
        ],
    },
    {
        "id": "notion",
        "name": "Notion",
        "subtitle": "البحث في صفحاتك وقواعد بياناتك وتلخيصها",
        "category": "productivity",
        "fields": [
            {
                "key": "integration_token",
                "label": "Internal Integration Secret",
                "secret": True,
                "placeholder": "ntn_...",
            },
        ],
    },
    {
        "id": "github",
        "name": "GitHub",
        "subtitle": "متابعة المستودعات والـ Issues والـ Pull Requests",
        "category": "developer",
        "fields": [
            {
                "key": "username",
                "label": "اسم المستخدم",
                "secret": False,
                "placeholder": "DeloNest",
            },
            {
                "key": "pat",
                "label": "Personal Access Token",
                "secret": True,
                "placeholder": "github_pat_...",
            },
        ],
    },
    {
        "id": "custom_mcp",
        "name": "إضافة مخصصة (MCP / Webhook)",
        "subtitle": "ربط أي خادم أدوات MCP أو Webhook خارجي",
        "category": "developer",
        "fields": [
            {"key": "label", "label": "اسم الإضافة", "secret": False, "placeholder": "أداة مخصصة"},
            {
                "key": "endpoint_url",
                "label": "رابط الخادم (HTTPS)",
                "secret": False,
                "placeholder": "https://mcp.example.com",
            },
            {
                "key": "api_key",
                "label": "مفتاح المصادقة (اختياري)",
                "secret": True,
                "placeholder": "••••••••",
            },
        ],
    },
]

_CATALOG_MAP = {item["id"]: item for item in INTEGRATION_CATALOG}


class ConfigureIntegrationRequest(BaseModel):
    enabled: bool = True
    values: dict[str, str] = Field(default_factory=dict)


async def _load_state(session: AsyncSession) -> dict[str, Any]:
    res = await session.execute(select(Setting).where(Setting.key == INTEGRATIONS_SETTINGS_KEY))
    row = res.scalar_one_or_none()
    if not row:
        return {}
    return dict(json.loads(row.value_json))


async def _save_state(session: AsyncSession, state: dict[str, Any]) -> None:
    now_iso = datetime.now(UTC).isoformat()
    res = await session.execute(select(Setting).where(Setting.key == INTEGRATIONS_SETTINGS_KEY))
    row = res.scalar_one_or_none()
    if row:
        row.value_json = json.dumps(state, ensure_ascii=False)
        row.updated_at = now_iso
    else:
        session.add(
            Setting(
                key=INTEGRATIONS_SETTINGS_KEY,
                value_json=json.dumps(state, ensure_ascii=False),
                updated_at=now_iso,
            )
        )


@router.get("")
async def list_integrations(
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    """جلب قائمة الإضافات المدعومة وحالة الربط (دون كشف أي أسرار مشفرة)."""
    saved = await _load_state(session)
    out: list[dict[str, Any]] = []
    for item in INTEGRATION_CATALOG:
        st = saved.get(item["id"], {})
        out.append(
            {
                **item,
                "connected": bool(st.get("connected", False)),
                "account_hint": st.get("account_hint", ""),
                "updated_at": st.get("updated_at"),
            }
        )
    return out


@router.post("/{integration_id}/configure")
async def configure_integration(
    integration_id: str,
    req: ConfigureIntegrationRequest,
    actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """حفظ إعدادات الإضافة وتشفير أسرارها في SecretVault (AES-256-GCM)."""
    spec = _CATALOG_MAP.get(integration_id)
    if not spec:
        raise HTTPException(status_code=404, detail="الإضافة غير موجودة")

    state = await _load_state(session)
    public_vals: dict[str, str] = {}
    account_hint = ""

    for field in spec["fields"]:
        key = field["key"]
        raw_val = (req.values.get(key) or "").strip()
        if not raw_val:
            continue
        if field["secret"]:
            await SecretVault.set_secret(
                session=session,
                name=f"int_{integration_id}_{key}",
                plaintext_value=raw_val,
                scope=f"integration:{integration_id}",
            )
        else:
            public_vals[key] = raw_val
            if not account_hint:
                account_hint = raw_val

    now_iso = datetime.now(UTC).isoformat()
    state[integration_id] = {
        "connected": req.enabled,
        "public_values": public_vals,
        "account_hint": account_hint,
        "updated_at": now_iso,
    }
    await _save_state(session, state)
    await append_audit_log(
        session=session,
        actor=actor,
        event="integration_configured",
        ref_id=integration_id,
        details={"connected": req.enabled},
    )
    await session.commit()
    return {
        "ok": True,
        "id": integration_id,
        "connected": req.enabled,
        "account_hint": account_hint,
    }


@router.delete("/{integration_id}")
async def disconnect_integration(
    integration_id: str,
    actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """فصل الإضافة وإلغاء ربطها."""
    if integration_id not in _CATALOG_MAP:
        raise HTTPException(status_code=404, detail="الإضافة غير موجودة")
    state = await _load_state(session)
    state.pop(integration_id, None)
    await _save_state(session, state)
    await append_audit_log(
        session=session,
        actor=actor,
        event="integration_disconnected",
        ref_id=integration_id,
    )
    await session.commit()
    return {"ok": True, "id": integration_id, "connected": False}
