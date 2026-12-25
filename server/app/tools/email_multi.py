"""أدوات البريد الإلكتروني الحقيقية متعددة الحسابات للوكيل (قراءة، تلخيص، بحث، وإرسال بموافقة HITL)."""

import asyncio
from typing import Any

from pydantic import BaseModel, Field

from app.api.email_accounts import (
    _imap_fetch_sync,
    _imap_read_one_sync,
    get_account_password,
    load_email_accounts,
)
from app.core.hitl.engine import hitl_engine
from app.core.safety.sanitize import wrap_untrusted
from app.db.base import async_session_factory
from app.tools.base import BaseTool


class EmailListRecentArgs(BaseModel):
    account_label: str | None = Field(
        default=None, description="اسم أو عنوان بريد معيّن (اختياري، اتركه فارغاً لجلب كل الحسابات)"
    )
    limit: int = Field(default=12, ge=1, le=30, description="عدد الرسائل")
    unread_only: bool = Field(default=False, description="جلب الرسائل غير المقروءة فقط")


class EmailListRecentTool(BaseTool):
    name: str = "email_list_recent"
    description: str = "جلب أحدث رسائل البريد الإلكتروني من جميع حسابات البريد المرتبطة (Gmail / Outlook / IMAP) لتلخيصها أو معرفة من أرسل للمستخدم."
    risk_tier: int = 1
    executor: str = "server"
    returns_untrusted: bool = True
    args_model: type[BaseModel] = EmailListRecentArgs

    async def run(self, args: BaseModel, ctx: dict[str, Any]) -> dict[str, Any]:
        assert isinstance(args, EmailListRecentArgs)
        async with async_session_factory() as session:
            # 1. الأولوية الأولى: الربط الرسمي OAuth2 (Gmail REST API / Microsoft Graph — 0.3 ثانية)
            from app.api.oauth_connect import oauth_list_recent_emails

            oauth_msgs: list[dict[str, Any]] = []
            for prov in ("google", "microsoft"):
                rows = await oauth_list_recent_emails(session, prov, limit=args.limit)
                for r in rows:
                    r["subject"] = wrap_untrusted(
                        r["subject"], source="email_subject", ref=r["uid"]
                    )
                    r["snippet"] = wrap_untrusted(
                        r["snippet"], source="email_snippet", ref=r["uid"]
                    )
                    oauth_msgs.append(r)

            accounts = await load_email_accounts(session)
            if not accounts and oauth_msgs:
                return {
                    "source": "official_oauth",
                    "count": len(oauth_msgs),
                    "messages": oauth_msgs[: args.limit],
                }

            if not accounts:
                # تراجع ذكي تلقائي: إذا كان Google أو Microsoft مسجلاً في متصفح سند الدائم، نفتح البريد منه مباشرة!
                from app.core.browser.service import browser_service

                svcs = {
                    s["id"]: s for s in browser_service.list_services_status() if s.get("connected")
                }
                target_url = None
                provider_name = ""
                if "google" in svcs:
                    target_url = "https://mail.google.com/mail/u/0/#inbox"
                    provider_name = "Google Gmail"
                elif "microsoft" in svcs:
                    target_url = "https://outlook.live.com/mail/0/"
                    provider_name = "Microsoft Outlook"

                if target_url:
                    try:
                        await browser_service.navigate(target_url, actor="agent")
                        if browser_service._page is not None:
                            await browser_service._page.wait_for_timeout(3500)
                        page = await browser_service.read_page_text(max_chars=6000)
                        return {
                            "source": "persistent_browser",
                            "provider": provider_name,
                            "url": page.get("url", target_url),
                            "title": page.get("title", ""),
                            "inbox_text": wrap_untrusted(
                                page.get("text", ""), source="browser_email", ref=target_url
                            ),
                        }
                    except Exception as e:  # noqa: BLE001
                        return {
                            "count": 0,
                            "error": f"تعذر قراءة {provider_name} عبر المتصفح الدائم: {e}",
                        }

                return {
                    "count": 0,
                    "error": "لا يوجد حساب بريد إلكتروني مرتبط بعد. سجّل دخولك في Google أو Microsoft من «الحسابات والخدمات».",
                }
            if args.account_label:
                q = args.account_label.lower().strip()
                accounts = [
                    a for a in accounts if q in a["label"].lower() or q in a["email"].lower()
                ]
            results: list[dict[str, Any]] = []
            errors: list[str] = []
            per_acc = max(4, args.limit // max(len(accounts), 1) + 2)
            for acc in accounts:
                pwd = await get_account_password(session, acc["id"])
                try:
                    rows = await asyncio.to_thread(
                        _imap_fetch_sync, acc, pwd, per_acc, args.unread_only, None
                    )
                    for r in rows:
                        r["subject"] = wrap_untrusted(
                            r["subject"], source="email_subject", ref=r["uid"]
                        )
                        r["snippet"] = wrap_untrusted(
                            r["snippet"], source="email_snippet", ref=r["uid"]
                        )
                        results.append(r)
                except Exception as e:  # noqa: BLE001
                    errors.append(f"{acc['label']}: {e}")
            return {"count": len(results), "messages": results[: args.limit], "errors": errors}


class EmailSearchArgs(BaseModel):
    query: str = Field(..., description="كلمة البحث في العنوان أو المرسل أو نص الإيميل")
    account_label: str | None = Field(default=None)
    limit: int = Field(default=10, ge=1, le=25)


class EmailSearchTool(BaseTool):
    name: str = "email_search"
    description: str = "البحث في جميع حسابات البريد الإلكتروني المرتبطة عن رسالة أو مرسل معيّن."
    risk_tier: int = 1
    executor: str = "server"
    returns_untrusted: bool = True
    args_model: type[BaseModel] = EmailSearchArgs

    async def run(self, args: BaseModel, ctx: dict[str, Any]) -> dict[str, Any]:
        assert isinstance(args, EmailSearchArgs)
        async with async_session_factory() as session:
            accounts = await load_email_accounts(session)
            if not accounts:
                return {"count": 0, "error": "لا يوجد حساب بريد إلكتروني مرتبط بعد."}
            if args.account_label:
                q = args.account_label.lower().strip()
                accounts = [
                    a for a in accounts if q in a["label"].lower() or q in a["email"].lower()
                ]
            results: list[dict[str, Any]] = []
            for acc in accounts:
                pwd = await get_account_password(session, acc["id"])
                try:
                    rows = await asyncio.to_thread(
                        _imap_fetch_sync, acc, pwd, args.limit, False, args.query
                    )
                    for r in rows:
                        r["subject"] = wrap_untrusted(
                            r["subject"], source="email_subject", ref=r["uid"]
                        )
                        r["snippet"] = wrap_untrusted(
                            r["snippet"], source="email_snippet", ref=r["uid"]
                        )
                        results.append(r)
                except Exception:  # noqa: BLE001
                    pass
            return {"count": len(results), "messages": results[: args.limit]}


class EmailReadArgs(BaseModel):
    account_id: str = Field(..., description="معرّف الحساب (مثل eml_...)")
    uid: str = Field(..., description="رقم الرسالة UID")


class EmailReadTool(BaseTool):
    name: str = "email_read"
    description: str = "قراءة النص الكامل لرسالة بريد إلكتروني محددة عبر account_id و uid."
    risk_tier: int = 1
    executor: str = "server"
    returns_untrusted: bool = True
    args_model: type[BaseModel] = EmailReadArgs

    async def run(self, args: BaseModel, ctx: dict[str, Any]) -> dict[str, Any]:
        assert isinstance(args, EmailReadArgs)
        async with async_session_factory() as session:
            accounts = await load_email_accounts(session)
            acc = next((a for a in accounts if a["id"] == args.account_id), None)
            if not acc:
                return {"found": False, "error": "الحساب غير موجود"}
            pwd = await get_account_password(session, acc["id"])
            res = await asyncio.to_thread(_imap_read_one_sync, acc, pwd, args.uid)
            if res.get("found"):
                res["body"] = wrap_untrusted(res.get("body", ""), source="email_body", ref=args.uid)
            return res


class EmailSendArgs(BaseModel):
    to: str = Field(..., description="عنوان البريد المستلم")
    subject: str = Field(..., description="موضوع الرسالة")
    body: str = Field(..., description="نص الرسالة الكامل")
    account_id: str | None = Field(default=None, description="معرف الحساب المرسل منه (اختياري)")


class EmailSendTool(BaseTool):
    name: str = "email_send"
    description: str = "اقتراح إرسال رسالة بريد إلكتروني من حساباتك المرتبطة؛ يتطلب موافقة بشرية (HITL) قبل الإرسال."
    risk_tier: int = 2
    executor: str = "email_multi"
    returns_untrusted: bool = False
    args_model: type[BaseModel] = EmailSendArgs

    async def run(self, args: BaseModel, ctx: dict[str, Any]) -> dict[str, Any]:
        assert isinstance(args, EmailSendArgs)
        device_id = ctx.get("device_id", "web_owner")
        async with async_session_factory() as session:
            # 1. الأولوية الأولى: OAuth2 الرسمي (Gmail API / Microsoft Graph)
            from app.api.oauth_connect import get_valid_oauth_access_token

            acc_id = ""
            from_label = ""
            for prov in ("google", "microsoft"):
                tok = await get_valid_oauth_access_token(session, prov)
                if tok:
                    acc_id = f"oauth:{prov}"
                    from_label = f"{prov.title()} OAuth ({tok[1]})"
                    break

            if not acc_id:
                accounts = await load_email_accounts(session)
                if accounts:
                    acc = next((a for a in accounts if a["id"] == args.account_id), accounts[0])
                    acc_id = acc["id"]
                    from_label = acc["email"]
                else:
                    from app.core.browser.service import browser_service

                    svcs = {
                        s["id"]: s
                        for s in browser_service.list_services_status()
                        if s.get("connected")
                    }
                    if "google" in svcs:
                        acc_id = "browser:google"
                        from_label = "Google Gmail (متصفح سند الدائم)"
                    elif "microsoft" in svcs:
                        acc_id = "browser:microsoft"
                        from_label = "Microsoft Outlook (متصفح سند الدائم)"
                    else:
                        return {
                            "status": "REJECTED",
                            "error": "لا يوجد حساب بريد مرتبط. سجّل الدخول في Google أو Microsoft من «الحسابات والخدمات».",
                        }

            action = await hitl_engine.create_action(
                session=session,
                device_id=device_id,
                tool=self,
                args_dict={
                    "account_id": acc_id,
                    "to": args.to,
                    "subject": args.subject,
                    "body": args.body,
                },
                session_tainted=bool(ctx.get("tainted", True)),
                recipient_info={"name": args.to, "phone": f"من: {from_label}"},
                conversation_id=ctx.get("conversation_id"),
            )
            await session.commit()
            return {
                "action_id": action.id,
                "status": "PENDING_APPROVAL",
                "message": f"جهّزت مسودة إيميل إلى {args.to} (عبر {from_label}) — ظهرت بطاقة الموافقة أدناه للاعتماد والإرسال الفوري.",
            }
