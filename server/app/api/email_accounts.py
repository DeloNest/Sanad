"""إدارة حسابات البريد المتعددة (Gmail / Outlook / iCloud / Yahoo / IMAP-SMTP) مع تشفير الأسرار في SecretVault."""

import asyncio
import contextlib
import email
import imaplib
import json
import smtplib
import uuid
from datetime import UTC, datetime
from email.header import decode_header
from email.message import EmailMessage
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.security import require_web_auth
from app.core.audit import append_audit_log
from app.core.safety.sandbox import SecretVault
from app.db.base import get_db_session
from app.db.models import EncryptedSecret, Setting

router = APIRouter(prefix="/v1/email", tags=["email"])

EMAIL_ACCOUNTS_KEY = "sanad_email_accounts_v3"

EMAIL_PROVIDER_PRESETS: dict[str, dict[str, Any]] = {
    "gmail": {
        "name": "Gmail (كلمة مرور تطبيق)",
        "imap_host": "imap.gmail.com",
        "imap_port": 993,
        "smtp_host": "smtp.gmail.com",
        "smtp_port": 465,
        "smtp_ssl": True,
        "help": "فعّل التحقق بخطوتين في حساب Google ثم أنشئ App Password من myaccount.google.com/apppasswords",
    },
    "outlook": {
        "name": "Outlook / Hotmail / Microsoft 365",
        "imap_host": "outlook.office365.com",
        "imap_port": 993,
        "smtp_host": "smtp.office365.com",
        "smtp_port": 587,
        "smtp_ssl": False,
        "help": "استخدم كلمة مرور التطبيق لحساب مايكروسوفت (مع تفعيل IMAP).",
    },
    "icloud": {
        "name": "iCloud Mail",
        "imap_host": "imap.mail.me.com",
        "imap_port": 993,
        "smtp_host": "smtp.mail.me.com",
        "smtp_port": 587,
        "smtp_ssl": False,
        "help": "أنشئ كلمة مرور مخصصة للتطبيق من appleid.apple.com.",
    },
    "yahoo": {
        "name": "Yahoo Mail",
        "imap_host": "imap.mail.yahoo.com",
        "imap_port": 993,
        "smtp_host": "smtp.mail.yahoo.com",
        "smtp_port": 465,
        "smtp_ssl": True,
        "help": "أنشئ App Password من إعدادات أمان Yahoo.",
    },
    "custom": {
        "name": "بريد مخصص (IMAP / SMTP)",
        "imap_host": "",
        "imap_port": 993,
        "smtp_host": "",
        "smtp_port": 465,
        "smtp_ssl": True,
        "help": "أدخل إعدادات خادم البريد الخاص بنطاقك أو عملك.",
    },
}


class EmailAccountCreate(BaseModel):
    label: str = Field(
        ..., min_length=1, max_length=60, description="اسم الحساب مثل: بريد العمل أو Gmail الشخصي"
    )
    provider: str = Field(default="gmail")
    email: str = Field(..., min_length=3, max_length=200)
    password: str = Field(..., min_length=1, max_length=300)
    imap_host: str | None = None
    imap_port: int | None = None
    smtp_host: str | None = None
    smtp_port: int | None = None
    smtp_ssl: bool | None = None


def _decode_mime(raw: str | None) -> str:
    if not raw:
        return ""
    parts: list[str] = []
    for chunk, enc in decode_header(raw):
        if isinstance(chunk, bytes):
            parts.append(chunk.decode(enc or "utf-8", errors="replace"))
        else:
            parts.append(str(chunk))
    return "".join(parts).strip()


def _extract_body(msg: email.message.Message, max_chars: int = 4000) -> str:
    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            disp = str(part.get("Content-Disposition") or "")
            if ctype == "text/plain" and "attachment" not in disp:
                payload = part.get_payload(decode=True)
                if isinstance(payload, bytes):
                    charset = part.get_content_charset() or "utf-8"
                    return payload.decode(charset, errors="replace").strip()[:max_chars]
        for part in msg.walk():
            if part.get_content_type() == "text/html":
                payload = part.get_payload(decode=True)
                if isinstance(payload, bytes):
                    import re

                    html = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
                    plain = re.sub(r"<[^>]+>", " ", html)
                    return " ".join(plain.split())[:max_chars]
        return ""
    payload = msg.get_payload(decode=True)
    if isinstance(payload, bytes):
        return payload.decode(msg.get_content_charset() or "utf-8", errors="replace").strip()[
            :max_chars
        ]
    return str(payload or "")[:max_chars]


async def load_email_accounts(session: AsyncSession) -> list[dict[str, Any]]:
    row = await session.scalar(select(Setting).where(Setting.key == EMAIL_ACCOUNTS_KEY))
    if not row or not row.value_json:
        return []
    try:
        data = json.loads(row.value_json)
        return data if isinstance(data, list) else []
    except Exception:  # noqa: BLE001
        return []


async def save_email_accounts(session: AsyncSession, accounts: list[dict[str, Any]]) -> None:
    now = datetime.now(UTC).isoformat()
    row = await session.scalar(select(Setting).where(Setting.key == EMAIL_ACCOUNTS_KEY))
    raw = json.dumps(accounts, ensure_ascii=False)
    if row:
        row.value_json = raw
        row.updated_at = now
    else:
        session.add(Setting(key=EMAIL_ACCOUNTS_KEY, value_json=raw, updated_at=now))
    await session.flush()


async def get_account_password(session: AsyncSession, account_id: str) -> str:
    val = await SecretVault.get_secret(session, f"email_acc.{account_id}.password")
    return val or ""


def _imap_test_sync(host: str, port: int, user: str, password: str) -> dict[str, Any]:
    conn = imaplib.IMAP4_SSL(host, port, timeout=15)
    try:
        conn.login(user, password)
        status_sel, count_data = conn.select("INBOX", readonly=True)
        total = (
            int(count_data[0].decode())
            if status_sel == "OK" and count_data and count_data[0]
            else 0
        )
        _, unseen_data = conn.search(None, "UNSEEN")
        unread = len(unseen_data[0].split()) if unseen_data and unseen_data[0] else 0
        return {"ok": True, "total_messages": total, "unread_count": unread}
    finally:
        with contextlib.suppress(Exception):
            conn.logout()


def _imap_fetch_sync(
    acc: dict[str, Any],
    password: str,
    limit: int = 12,
    unread_only: bool = False,
    query: str | None = None,
) -> list[dict[str, Any]]:
    conn = imaplib.IMAP4_SSL(acc["imap_host"], int(acc["imap_port"]), timeout=20)
    results: list[dict[str, Any]] = []
    try:
        conn.login(acc["email"], password)
        conn.select("INBOX", readonly=True)
        criteria = "UNSEEN" if unread_only else "ALL"
        _, data = conn.uid("search", None, criteria)
        uids = data[0].split() if data and data[0] else []
        # جلب أحدث الرسائل أولاً (نفحص عدداً أكبر قليلاً عند البحث النصي العربي)
        scan_limit = max(limit * 4, 40) if query else limit
        recent_uids = list(reversed(uids[-scan_limit:]))
        q_low = (query or "").strip().lower()

        for uid_b in recent_uids:
            uid_s = uid_b.decode()
            _, msg_data = conn.uid("fetch", uid_b, "(RFC822.HEADER BODY.PEEK[TEXT]<0.1200>)")
            if not msg_data:
                continue
            raw_hdr = b""
            raw_txt = b""
            for part in msg_data:
                if isinstance(part, tuple):
                    meta = part[0].decode(errors="ignore").upper()
                    if "HEADER" in meta:
                        raw_hdr = part[1]
                    else:
                        raw_txt = part[1]
            hdr_msg = email.message_from_bytes(raw_hdr)
            subject = _decode_mime(hdr_msg.get("Subject")) or "(بدون موضوع)"
            sender = _decode_mime(hdr_msg.get("From"))
            date_str = str(hdr_msg.get("Date") or "")
            snippet = raw_txt.decode("utf-8", errors="replace").strip()
            snippet = " ".join(snippet.split())[:260]

            if q_low and q_low not in f"{subject} {sender} {snippet}".lower():
                continue

            results.append(
                {
                    "account_id": acc["id"],
                    "account_label": acc["label"],
                    "account_email": acc["email"],
                    "uid": uid_s,
                    "subject": subject,
                    "from": sender,
                    "date": date_str,
                    "snippet": snippet,
                }
            )
            if len(results) >= limit:
                break
        return results
    finally:
        with contextlib.suppress(Exception):
            conn.logout()


def _imap_read_one_sync(acc: dict[str, Any], password: str, uid: str) -> dict[str, Any]:
    conn = imaplib.IMAP4_SSL(acc["imap_host"], int(acc["imap_port"]), timeout=20)
    try:
        conn.login(acc["email"], password)
        conn.select("INBOX", readonly=True)
        _, msg_data = conn.uid("fetch", uid.encode(), "(RFC822)")
        raw = b""
        for part in msg_data or []:
            if isinstance(part, tuple):
                raw = part[1]
                break
        if not raw:
            return {"found": False}
        msg = email.message_from_bytes(raw)
        return {
            "found": True,
            "account_id": acc["id"],
            "account_label": acc["label"],
            "uid": uid,
            "subject": _decode_mime(msg.get("Subject")),
            "from": _decode_mime(msg.get("From")),
            "to": _decode_mime(msg.get("To")),
            "date": str(msg.get("Date") or ""),
            "body": _extract_body(msg, max_chars=5000),
        }
    finally:
        with contextlib.suppress(Exception):
            conn.logout()


def _smtp_send_sync(
    acc: dict[str, Any], password: str, to_addr: str, subject: str, body: str
) -> None:
    msg = EmailMessage()
    msg["From"] = acc["email"]
    msg["To"] = to_addr
    msg["Subject"] = subject
    msg.set_content(body)

    host = acc["smtp_host"]
    port = int(acc["smtp_port"])
    if acc.get("smtp_ssl", True):
        with smtplib.SMTP_SSL(host, port, timeout=20) as server:
            server.login(acc["email"], password)
            server.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=20) as server:
            server.starttls()
            server.login(acc["email"], password)
            server.send_message(msg)


async def send_email_via_account(
    session: AsyncSession,
    account_id: str,
    to_addr: str,
    subject: str,
    body: str,
) -> dict[str, Any]:
    accounts = await load_email_accounts(session)
    target = next((a for a in accounts if a["id"] == account_id), None)
    if not target and accounts:
        target = accounts[0]
    if not target:
        raise RuntimeError("لا يوجد حساب بريد إلكتروني مرتبط حالياً.")
    pwd = await get_account_password(session, target["id"])
    if not pwd:
        raise RuntimeError(f"كلمة مرور حساب البريد ({target['label']}) غير محفوظة.")
    await asyncio.to_thread(_smtp_send_sync, target, pwd, to_addr, subject, body)
    return {"ok": True, "from": target["email"], "to": to_addr, "subject": subject}


@router.get("/accounts")
async def list_email_accounts(
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    accounts = await load_email_accounts(session)
    return {"accounts": accounts, "presets": EMAIL_PROVIDER_PRESETS}


@router.post("/accounts")
async def add_email_account(
    req: EmailAccountCreate,
    actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    preset = EMAIL_PROVIDER_PRESETS.get(req.provider, EMAIL_PROVIDER_PRESETS["custom"])
    imap_host = (req.imap_host or preset["imap_host"]).strip()
    smtp_host = (req.smtp_host or preset["smtp_host"]).strip()
    if not imap_host or not smtp_host:
        raise HTTPException(status_code=400, detail="أدخل خادم IMAP و SMTP بشكل صحيح.")

    acc_id = f"eml_{uuid.uuid4().hex[:12]}"
    acc = {
        "id": acc_id,
        "label": req.label.strip(),
        "provider": req.provider,
        "email": req.email.strip(),
        "imap_host": imap_host,
        "imap_port": int(req.imap_port or preset["imap_port"]),
        "smtp_host": smtp_host,
        "smtp_port": int(req.smtp_port or preset["smtp_port"]),
        "smtp_ssl": bool(preset["smtp_ssl"] if req.smtp_ssl is None else req.smtp_ssl),
        "created_at": datetime.now(UTC).isoformat(),
    }

    await SecretVault.set_secret(session, f"email_acc.{acc_id}.password", req.password.strip())
    accounts = await load_email_accounts(session)
    accounts.append(acc)
    await save_email_accounts(session, accounts)
    await append_audit_log(
        session,
        actor=actor,
        event="email_account_added",
        ref_id=acc_id,
        details={"email": acc["email"]},
    )
    await session.commit()
    return {"ok": True, "account": acc}


@router.post("/accounts/{account_id}/test")
async def test_email_account(
    account_id: str,
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    accounts = await load_email_accounts(session)
    acc = next((a for a in accounts if a["id"] == account_id), None)
    if not acc:
        raise HTTPException(status_code=404, detail="حساب البريد غير موجود")
    pwd = await get_account_password(session, account_id)
    try:
        res = await asyncio.to_thread(
            _imap_test_sync, acc["imap_host"], int(acc["imap_port"]), acc["email"], pwd
        )
        return res
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e)}


@router.delete("/accounts/{account_id}")
async def delete_email_account(
    account_id: str,
    actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    accounts = await load_email_accounts(session)
    new_list = [a for a in accounts if a["id"] != account_id]
    if len(new_list) == len(accounts):
        raise HTTPException(status_code=404, detail="حساب البريد غير موجود")
    await save_email_accounts(session, new_list)
    await session.execute(
        delete(EncryptedSecret).where(EncryptedSecret.name == f"email_acc.{account_id}.password")
    )
    await append_audit_log(session, actor=actor, event="email_account_deleted", ref_id=account_id)
    await session.commit()
    return {"ok": True}


@router.get("/messages")
async def get_unified_inbox(
    account_id: str | None = None,
    unread_only: bool = False,
    q: str | None = None,
    limit: int = Query(default=15, ge=1, le=50),
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    accounts = await load_email_accounts(session)
    if account_id:
        accounts = [a for a in accounts if a["id"] == account_id]
    if not accounts:
        return {"messages": [], "errors": []}

    all_msgs: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    per_acc = max(4, limit // max(len(accounts), 1) + 2)
    for acc in accounts:
        pwd = await get_account_password(session, acc["id"])
        if not pwd:
            errors.append({"account": acc["label"], "error": "كلمة المرور غير محفوظة"})
            continue
        try:
            msgs = await asyncio.to_thread(_imap_fetch_sync, acc, pwd, per_acc, unread_only, q)
            all_msgs.extend(msgs)
        except Exception as e:  # noqa: BLE001
            errors.append({"account": acc["label"], "error": str(e)})

    return {"messages": all_msgs[:limit], "errors": errors}
