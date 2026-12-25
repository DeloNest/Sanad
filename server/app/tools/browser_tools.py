"""أدوات متصفح سند الدائم للوكيل (فتح، قراءة، تفاعل، والرد عبر WhatsApp/Telegram Web بموافقة HITL)."""

from typing import Any

from pydantic import BaseModel, Field

from app.core.browser.service import browser_service
from app.core.hitl.engine import hitl_engine
from app.core.safety.sanitize import wrap_untrusted
from app.db.base import async_session_factory
from app.tools.base import BaseTool


class BrowserOpenArgs(BaseModel):
    url: str = Field(
        ...,
        description="رابط الموقع المراد فتحه (مثل https://web.whatsapp.com أو https://www.linkedin.com/jobs)",
    )


class BrowserOpenTool(BaseTool):
    name: str = "browser_open"
    description: str = "فتح موقع في متصفح سند الدائم (يحتفظ بجلسات تسجيل الدخول لواتساب ويب وتيليجرام وLinkedIn وغيرها) وقراءة محتواه."
    risk_tier: int = 1
    executor: str = "server"
    returns_untrusted: bool = True
    args_model: type[BaseModel] = BrowserOpenArgs

    async def run(self, args: BaseModel, ctx: dict[str, Any]) -> dict[str, Any]:
        assert isinstance(args, BrowserOpenArgs)
        try:
            nav = await browser_service.navigate(args.url, actor="agent")
            page = await browser_service.read_page_text(max_chars=5500)
            return {
                "ok": True,
                "url": nav["url"],
                "title": nav["title"],
                "content": wrap_untrusted(page["text"], source="browser", ref=nav["url"]),
                "truncated": page["truncated"],
            }
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}


class BrowserReadArgs(BaseModel):
    max_chars: int = Field(default=5500, ge=500, le=12000)


class BrowserReadTool(BaseTool):
    name: str = "browser_read"
    description: str = "قراءة محتوى الصفحة المفتوحة حالياً في متصفح سند الدائم (مثل أحدث محادثات واتساب ويب أو صفحة الوظائف)."
    risk_tier: int = 1
    executor: str = "server"
    returns_untrusted: bool = True
    args_model: type[BaseModel] = BrowserReadArgs

    async def run(self, args: BaseModel, ctx: dict[str, Any]) -> dict[str, Any]:
        assert isinstance(args, BrowserReadArgs)
        if not browser_service.is_running:
            return {
                "ok": False,
                "error": "متصفح سند غير مشغّل حالياً. استخدم browser_open لفتح الموقع المطلوب أولاً.",
            }
        page = await browser_service.read_page_text(max_chars=args.max_chars)
        return {
            "ok": True,
            "url": page["url"],
            "title": page["title"],
            "content": wrap_untrusted(page["text"], source="browser", ref=page["url"]),
            "truncated": page["truncated"],
        }


class BrowserInteractArgs(BaseModel):
    action: str = Field(..., description="نوع التفاعل: click | fill | press | scroll")
    selector: str | None = Field(default=None, description="محدد CSS أو النص الظاهر للعنصر")
    text: str | None = Field(default=None, description="النص للكتابة في حقل البحث أو النموذج")
    key: str | None = Field(default="Enter", description="المفتاح عند action=press")
    delta_y: int = Field(default=500, description="مسافة التمرير عند action=scroll")


class BrowserInteractTool(BaseTool):
    name: str = "browser_interact"
    description: str = (
        "التنقل داخل الصفحة المفتوحة في متصفح سند (نقر على محادثة أو بحث أو تمرير) لقراءة التفاصيل. "
        "لا تستخدمها لإرسال رسائل؛ استخدم browser_send_message للردود."
    )
    risk_tier: int = 1
    executor: str = "server"
    returns_untrusted: bool = True
    args_model: type[BaseModel] = BrowserInteractArgs

    async def run(self, args: BaseModel, ctx: dict[str, Any]) -> dict[str, Any]:
        assert isinstance(args, BrowserInteractArgs)
        try:
            page = await browser_service.agent_interact(
                action=args.action,
                selector=args.selector,
                text=args.text,
                key=args.key,
                delta_y=args.delta_y,
            )
            return {
                "ok": True,
                "url": page["url"],
                "title": page["title"],
                "content": wrap_untrusted(page["text"], source="browser", ref=page["url"]),
            }
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}


class BrowserSendMessageArgs(BaseModel):
    platform: str = Field(..., description="المنصة: whatsapp_web أو telegram_web")
    recipient: str = Field(..., description="اسم جهة الاتصال أو المحادثة بدقة")
    message: str = Field(..., description="نص الرسالة المقترح إرساله بعد اعتماد المستخدم")


class BrowserSendMessageTool(BaseTool):
    name: str = "browser_send_message"
    description: str = (
        "اقتراح إرسال رسالة فردية عبر WhatsApp Web أو Telegram Web في متصفح سند الدائم. "
        "يمر إلزامياً عبر موافقة بشرية (HITL) ولا يرسل شيئاً بدون اعتمادك."
    )
    risk_tier: int = 2
    executor: str = "browser"
    returns_untrusted: bool = False
    args_model: type[BaseModel] = BrowserSendMessageArgs

    async def run(self, args: BaseModel, ctx: dict[str, Any]) -> dict[str, Any]:
        assert isinstance(args, BrowserSendMessageArgs)
        device_id = ctx.get("device_id", "web_owner")
        async with async_session_factory() as session:
            action = await hitl_engine.create_action(
                session=session,
                device_id=device_id,
                tool=self,
                args_dict={
                    "platform": args.platform,
                    "recipient": args.recipient,
                    "text": args.message,
                },
                session_tainted=bool(ctx.get("tainted", True)),
                recipient_info={"name": args.recipient, "phone": args.platform},
                extra_warnings=[
                    "سيتم الإرسال عبر متصفح سند الدائم بعد موافقتك (رسالة فردية بوتيرة طبيعية)."
                ],
            )
            await session.commit()
            return {
                "action_id": action.id,
                "status": "PENDING_APPROVAL",
                "message": f"جهّزت مسودة رسالة إلى {args.recipient} عبر {args.platform} بانتظار اعتمادك.",
            }
