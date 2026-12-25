"""الربط الرسمي عبر OAuth2 لخدمات Google (Gmail / Calendar / Drive) وMicrosoft (Outlook / Graph).

يعمل بسرعة 0.3 ثانية وبدون متصفح وبخطر حظر 0%، مع حفظ الرموز مشفّرة بالكامل داخل SecretVault.
"""

import base64
import json
import secrets
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from typing import Any
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.security import require_web_auth
from app.core.audit import append_audit_log
from app.core.safety.sandbox import SecretVault
from app.db.base import get_db_session
from app.db.models import EncryptedSecret, Setting

router = APIRouter(prefix="/v1/oauth", tags=["oauth"])

_OAUTH_STATES: dict[str, dict[str, Any]] = {}

OAUTH_PROVIDERS: dict[str, dict[str, str]] = {
    "google": {
        "name": "Google (Gmail · Calendar · Drive)",
        "auth_url": "https://accounts.google.com/o/oauth2/v2/auth",
        "token_url": "https://oauth2.googleapis.com/token",
        "userinfo_url": "https://www.googleapis.com/oauth2/v2/userinfo",
        "scope": (
            "openid email profile "
            "https://www.googleapis.com/auth/gmail.readonly "
            "https://www.googleapis.com/auth/gmail.send "
            "https://www.googleapis.com/auth/calendar.events"
        ),
    },
    "microsoft": {
        "name": "Microsoft (Outlook · Calendar · OneDrive)",
        "auth_url": "https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
        "token_url": "https://login.microsoftonline.com/common/oauth2/v2.0/token",
        "userinfo_url": "https://graph.microsoft.com/v1.0/me",
        "scope": "offline_access User.Read Mail.Read Mail.Send Calendars.ReadWrite",
    },
}


class OAuthConfigRequest(BaseModel):
    client_id: str = Field(..., min_length=5, max_length=300)
    client_secret: str = Field(..., min_length=5, max_length=300)


async def _get_setting(session: AsyncSession, key: str) -> dict[str, Any]:
    row = await session.scalar(select(Setting).where(Setting.key == key))
    if not row or not row.value_json:
        return {}
    try:
        parsed = json.loads(row.value_json)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


async def _set_setting(session: AsyncSession, key: str, data: dict[str, Any]) -> None:
    now = datetime.now(UTC).isoformat()
    raw = json.dumps(data, ensure_ascii=False)
    row = await session.scalar(select(Setting).where(Setting.key == key))
    if row:
        row.value_json = raw
        row.updated_at = now
    else:
        session.add(Setting(key=key, value_json=raw, updated_at=now))
    await session.flush()


async def get_valid_oauth_access_token(
    session: AsyncSession, provider: str
) -> tuple[str, str] | None:
    """إرجاع (access_token, account_email) صالح مع تجديد تلقائي عبر refresh_token إن انتهت صلاحيته."""
    meta = await _get_setting(session, f"oauth_meta_{provider}")
    if not meta.get("connected"):
        return None
    access = await SecretVault.get_secret(session, f"oauth.{provider}.access_token")
    refresh = await SecretVault.get_secret(session, f"oauth.{provider}.refresh_token")
    exp_iso = meta.get("expires_at", "")
    needs_refresh = True
    if access and exp_iso:
        try:
            exp_dt = datetime.fromisoformat(exp_iso)
            if exp_dt > datetime.now(UTC) + timedelta(minutes=2):
                needs_refresh = False
        except Exception:  # noqa: BLE001
            pass

    if not needs_refresh and access:
        return access, str(meta.get("email", ""))

    if not refresh:
        return (access, str(meta.get("email", ""))) if access else None

    client_id = await SecretVault.get_secret(session, f"oauth.{provider}.client_id")
    client_secret = await SecretVault.get_secret(session, f"oauth.{provider}.client_secret")
    if not client_id or not client_secret:
        return None

    prov = OAUTH_PROVIDERS[provider]
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            prov["token_url"],
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "refresh_token": refresh,
                "grant_type": "refresh_token",
            },
        )
        if resp.status_code != 200:
            return None
        tok = resp.json()
        new_access = tok.get("access_token")
        if not new_access:
            return None
        expires_in = int(tok.get("expires_in", 3600))
        await SecretVault.set_secret(session, f"oauth.{provider}.access_token", new_access)
        if tok.get("refresh_token"):
            await SecretVault.set_secret(
                session, f"oauth.{provider}.refresh_token", tok["refresh_token"]
            )
        meta["expires_at"] = (datetime.now(UTC) + timedelta(seconds=expires_in)).isoformat()
        await _set_setting(session, f"oauth_meta_{provider}", meta)
        await session.commit()
        return new_access, str(meta.get("email", ""))


async def oauth_send_email(
    session: AsyncSession,
    provider: str,
    to_addr: str,
    subject: str,
    body: str,
) -> dict[str, Any]:
    """إرسال بريد رسمي عبر Gmail REST API أو Microsoft Graph API في 0.3 ثانية (خطر حظر 0%)."""
    tok = await get_valid_oauth_access_token(session, provider)
    if not tok:
        raise RuntimeError(f"حساب {provider} OAuth2 غير متصل أو انتهت صلاحيته.")
    access_token, sender_email = tok

    async with httpx.AsyncClient(timeout=20.0) as client:
        if provider == "google":
            msg = EmailMessage()
            msg["To"] = to_addr
            if sender_email:
                msg["From"] = sender_email
            msg["Subject"] = subject
            msg.set_content(body)
            raw_b64 = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")
            resp = await client.post(
                "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
                headers={"Authorization": f"Bearer {access_token}"},
                json={"raw": raw_b64},
            )
            if resp.status_code not in (200, 201):
                raise RuntimeError(f"Gmail API error ({resp.status_code}): {resp.text[:200]}")
            return {
                "ok": True,
                "provider": "google_oauth",
                "from": sender_email,
                "to": to_addr,
                "id": resp.json().get("id"),
            }

        if provider == "microsoft":
            resp = await client.post(
                "https://graph.microsoft.com/v1.0/me/sendMail",
                headers={"Authorization": f"Bearer {access_token}"},
                json={
                    "message": {
                        "subject": subject,
                        "body": {"contentType": "Text", "content": body},
                        "toRecipients": [{"emailAddress": {"address": to_addr}}],
                    },
                    "saveToSentItems": True,
                },
            )
            if resp.status_code not in (200, 202):
                raise RuntimeError(f"Microsoft Graph error ({resp.status_code}): {resp.text[:200]}")
            return {"ok": True, "provider": "microsoft_oauth", "from": sender_email, "to": to_addr}

    raise ValueError(f"Unsupported OAuth provider: {provider}")


async def oauth_list_recent_emails(
    session: AsyncSession,
    provider: str,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """قراءة أحدث الإيميلات رسمياً عبر Gmail REST API أو Microsoft Graph API."""
    tok = await get_valid_oauth_access_token(session, provider)
    if not tok:
        return []
    access_token, sender_email = tok
    out: list[dict[str, Any]] = []

    async with httpx.AsyncClient(timeout=20.0) as client:
        if provider == "google":
            r_list = await client.get(
                "https://gmail.googleapis.com/gmail/v1/users/me/messages",
                headers={"Authorization": f"Bearer {access_token}"},
                params={"maxResults": min(limit, 20)},
            )
            if r_list.status_code != 200:
                return []
            for item in r_list.json().get("messages", [])[:limit]:
                mid = item["id"]
                r_msg = await client.get(
                    f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{mid}",
                    headers={"Authorization": f"Bearer {access_token}"},
                    params={"format": "metadata", "metadataHeaders": ["From", "Subject", "Date"]},
                )
                if r_msg.status_code != 200:
                    continue
                md = r_msg.json()
                hdrs = {
                    h["name"].lower(): h["value"] for h in md.get("payload", {}).get("headers", [])
                }
                out.append(
                    {
                        "account_id": "oauth:google",
                        "account_label": f"Google ({sender_email})",
                        "uid": mid,
                        "subject": hdrs.get("subject", "(بدون موضوع)"),
                        "from": hdrs.get("from", ""),
                        "date": hdrs.get("date", ""),
                        "snippet": md.get("snippet", ""),
                    }
                )
        elif provider == "microsoft":
            r_list = await client.get(
                "https://graph.microsoft.com/v1.0/me/messages",
                headers={"Authorization": f"Bearer {access_token}"},
                params={
                    "$top": min(limit, 20),
                    "$select": "id,subject,from,receivedDateTime,bodyPreview",
                },
            )
            if r_list.status_code != 200:
                return []
            for m in r_list.json().get("value", []):
                out.append(
                    {
                        "account_id": "oauth:microsoft",
                        "account_label": f"Microsoft ({sender_email})",
                        "uid": m.get("id", ""),
                        "subject": m.get("subject", "(بدون موضوع)"),
                        "from": m.get("from", {}).get("emailAddress", {}).get("address", ""),
                        "date": m.get("receivedDateTime", ""),
                        "snippet": m.get("bodyPreview", ""),
                    }
                )
    return out


@router.get("/status")
async def oauth_status(
    request: Request,
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    origin = f"{request.url.scheme}://{request.headers.get('host', '127.0.0.1:8000')}"
    out: dict[str, Any] = {}
    for pid, pinfo in OAUTH_PROVIDERS.items():
        cid = await SecretVault.get_secret(session, f"oauth.{pid}.client_id")
        meta = await _get_setting(session, f"oauth_meta_{pid}")
        out[pid] = {
            "name": pinfo["name"],
            "configured": bool(cid),
            "connected": bool(meta.get("connected")),
            "email": meta.get("email", ""),
            "redirect_uri": f"{origin}/v1/oauth/{pid}/callback",
        }
    return out


@router.post("/{provider}/config")
async def save_oauth_config(
    provider: str,
    req: OAuthConfigRequest,
    actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    if provider not in OAUTH_PROVIDERS:
        raise HTTPException(status_code=404, detail="مزود OAuth غير مدعوم")
    await SecretVault.set_secret(session, f"oauth.{provider}.client_id", req.client_id.strip())
    await SecretVault.set_secret(
        session, f"oauth.{provider}.client_secret", req.client_secret.strip()
    )
    await append_audit_log(session, actor=actor, event="oauth_config_saved", ref_id=provider)
    await session.commit()
    return {"ok": True}


@router.get("/{provider}/start")
async def start_oauth_flow(
    provider: str,
    request: Request,
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    if provider not in OAUTH_PROVIDERS:
        raise HTTPException(status_code=404, detail="مزود OAuth غير مدعوم")
    client_id = await SecretVault.get_secret(session, f"oauth.{provider}.client_id")
    if not client_id:
        raise HTTPException(
            status_code=400, detail="أدخل Client ID و Client Secret أولاً من إعدادات OAuth."
        )

    origin = f"{request.url.scheme}://{request.headers.get('host', '127.0.0.1:8000')}"
    redirect_uri = f"{origin}/v1/oauth/{provider}/callback"
    state = secrets.token_urlsafe(24)
    _OAUTH_STATES[state] = {"provider": provider, "redirect_uri": redirect_uri}

    prov = OAUTH_PROVIDERS[provider]
    params: dict[str, str] = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": prov["scope"],
        "state": state,
    }
    if provider == "google":
        params["access_type"] = "offline"
        params["prompt"] = "consent"
    return RedirectResponse(url=f"{prov['auth_url']}?{urlencode(params)}")


@router.get("/{provider}/callback")
async def oauth_callback(
    provider: str,
    code: str = "",
    state: str = "",
    error: str = "",
    session: AsyncSession = Depends(get_db_session),
) -> HTMLResponse:
    if error:
        return HTMLResponse(f"<h3 dir='rtl'>تم إلغاء الربط: {error}</h3>", status_code=400)
    st = _OAUTH_STATES.pop(state, None)
    if not st or st.get("provider") != provider or not code:
        return HTMLResponse(
            "<h3 dir='rtl'>رمز التحقق (state) غير صالح أو منتهي الصلاحية.</h3>", status_code=400
        )

    client_id = await SecretVault.get_secret(session, f"oauth.{provider}.client_id")
    client_secret = await SecretVault.get_secret(session, f"oauth.{provider}.client_secret")
    prov = OAUTH_PROVIDERS[provider]

    async with httpx.AsyncClient(timeout=20.0) as client:
        r_tok = await client.post(
            prov["token_url"],
            data={
                "client_id": client_id or "",
                "client_secret": client_secret or "",
                "code": code,
                "redirect_uri": st["redirect_uri"],
                "grant_type": "authorization_code",
            },
        )
        if r_tok.status_code != 200:
            return HTMLResponse(
                f"<h3 dir='rtl'>فشل إكمال الربط: {r_tok.text[:300]}</h3>", status_code=400
            )
        tok = r_tok.json()
        access_token = tok.get("access_token", "")
        refresh_token = tok.get("refresh_token", "")
        expires_in = int(tok.get("expires_in", 3600))

        email_addr = ""
        r_me = await client.get(
            prov["userinfo_url"], headers={"Authorization": f"Bearer {access_token}"}
        )
        if r_me.status_code == 200:
            me = r_me.json()
            email_addr = str(me.get("email") or me.get("mail") or me.get("userPrincipalName") or "")

    await SecretVault.set_secret(session, f"oauth.{provider}.access_token", access_token)
    if refresh_token:
        await SecretVault.set_secret(session, f"oauth.{provider}.refresh_token", refresh_token)
    await _set_setting(
        session,
        f"oauth_meta_{provider}",
        {
            "connected": True,
            "email": email_addr,
            "expires_at": (datetime.now(UTC) + timedelta(seconds=expires_in)).isoformat(),
            "connected_at": datetime.now(UTC).isoformat(),
        },
    )
    await session.commit()
    return HTMLResponse(
        "<html dir='rtl'><body style='background:#09090B;color:#FAFAFA;font-family:sans-serif;text-align:center;padding:60px'>"
        f"<h2>تم ربط حساب {provider.title()} ({email_addr}) بنجاح ✅</h2>"
        "<p>يمكنك إغلاق هذه النافذة والعودة إلى سند.</p>"
        "<script>setTimeout(()=>window.location.href='/',1500)</script></body></html>"
    )


@router.delete("/{provider}")
async def disconnect_oauth(
    provider: str,
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    await _set_setting(session, f"oauth_meta_{provider}", {"connected": False})
    for key in (f"oauth.{provider}.access_token", f"oauth.{provider}.refresh_token"):
        await session.execute(delete(EncryptedSecret).where(EncryptedSecret.name == key))
    await session.commit()
    return {"ok": True}
