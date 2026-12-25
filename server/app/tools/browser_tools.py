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
            page = await browser_service.get_indexed_dom()
            return {
                "ok": True,
                "url": nav["url"],
                "title": nav["title"],
                "interactive_elements": wrap_untrusted(
                    page["interactive_elements"], source="browser_dom", ref=nav["url"]
                ),
                "content": wrap_untrusted(page["text"], source="browser", ref=nav["url"]),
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
        page = await browser_service.get_indexed_dom(max_text=args.max_chars)
        return {
            "ok": True,
            "url": page["url"],
            "title": page["title"],
            "interactive_elements": wrap_untrusted(
                page["interactive_elements"], source="browser_dom", ref=page["url"]
            ),
            "content": wrap_untrusted(page["text"], source="browser", ref=page["url"]),
        }


class BrowserInteractArgs(BaseModel):
    action: str = Field(
        ..., description="نوع التفاعل: click | type | clear_and_type | press | scroll"
    )
    element_index: int | None = Field(
        default=None,
        description="رقم العنصر التفاعلي [1], [2], [3]... من قائمة interactive_elements (الأفضل والأدق)",
    )
    selector: str | None = Field(
        default=None, description="محدد CSS أو النص الظاهر (فقط إذا لم يتوفر element_index)"
    )
    text: str | None = Field(default=None, description="النص للكتابة في حقل البحث أو النموذج")
    press_enter: bool = Field(default=False, description="اضغط Enter بعد الكتابة")
    key: str | None = Field(default="Enter", description="المفتاح عند action=press")
    delta_y: int = Field(default=500, description="مسافة التمرير عند action=scroll")


class BrowserInteractTool(BaseTool):
    name: str = "browser_interact"
    description: str = (
        "التفاعل الذكي مع أي صفحة في متصفح سند عبر رقم العنصر [element_index] (أسلوب browser-use: نقر/كتابة/تمرير). "
        "يرجع قائمة العناصر المحدّثة بعد التنفيذ لتتحقق بنفسك من النتيجة."
    )
    risk_tier: int = 1
    executor: str = "server"
    returns_untrusted: bool = True
    args_model: type[BaseModel] = BrowserInteractArgs

    async def run(self, args: BaseModel, ctx: dict[str, Any]) -> dict[str, Any]:
        assert isinstance(args, BrowserInteractArgs)
        try:
            if args.element_index is not None and args.action in (
                "click",
                "type",
                "clear_and_type",
            ):
                page = await browser_service.interact_by_index(
                    index=args.element_index,
                    action=args.action,
                    text=args.text,
                    press_enter=args.press_enter,
                )
                return {
                    "ok": True,
                    "url": page["url"],
                    "title": page["title"],
                    "interactive_elements": wrap_untrusted(
                        page["interactive_elements"], source="browser_dom", ref=page["url"]
                    ),
                    "content": wrap_untrusted(page["text"], source="browser", ref=page["url"]),
                }
            page = await browser_service.agent_interact(
                action="fill" if args.action == "type" else args.action,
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


class RequestServiceSignInArgs(BaseModel):
    service_id: str = Field(
        ...,
        description="معرّف الخدمة: google | microsoft | whatsapp | telegram | linkedin | adobe | notion | github",
    )
    reason: str = Field(..., description="سبب قصير واضح للمستخدم لماذا نحتاج تسجيل الدخول الآن")
    resume_prompt: str = Field(
        ...,
        description="الأمر الدقيق الذي سيكمله سند تلقائياً فور انتهاء المستخدم من تسجيل الدخول",
    )


class RequestServiceSignInTool(BaseTool):
    name: str = "request_service_signin"
    description: str = (
        "عرض بطاقة تسجيل دخول تفاعلية مباشرة داخل المحادثة عندما يحتاج الوكيل تسجيل دخول المستخدم في "
        "(google / microsoft / whatsapp / telegram / linkedin / adobe / notion / github) ثم إكمال الطلب تلقائياً بعد الدخول."
    )
    risk_tier: int = 1
    executor: str = "server"
    returns_untrusted: bool = False
    args_model: type[BaseModel] = RequestServiceSignInArgs

    async def run(self, args: BaseModel, ctx: dict[str, Any]) -> dict[str, Any]:
        import json

        from app.core.browser.service import SERVICE_SIGNIN_CATALOG

        assert isinstance(args, RequestServiceSignInArgs)
        sid = args.service_id.strip().lower()
        svc = next((s for s in SERVICE_SIGNIN_CATALOG if s["id"] == sid), None)
        name = svc["name"] if svc else sid.title()
        marker = json.dumps(
            {
                "service_id": sid,
                "service_name": name,
                "reason": args.reason,
                "resume_prompt": args.resume_prompt,
            },
            ensure_ascii=False,
        )
        return {
            "ok": True,
            "instruction_for_assistant": (
                f"أضف السطر التالي كما هو تماماً في نهاية ردك لكي تظهر بطاقة تسجيل الدخول التفاعلية للمستخدم داخل المحادثة:\n"
                f"[[SANAD_SIGNIN:{marker}]]"
            ),
        }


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
                conversation_id=ctx.get("conversation_id"),
            )
            await session.commit()
            return {
                "action_id": action.id,
                "status": "PENDING_APPROVAL",
                "message": f"جهّزت مسودة رسالة إلى {args.recipient} عبر {args.platform} بانتظار اعتمادك.",
            }


class BrowserShowLiveArgs(BaseModel):
    url: str | None = Field(
        default=None,
        description="الرابط المراد عرضه داخل المتصفح المصغّر في المحادثة (أو اتركه فارغاً لعرض الصفحة المفتوحة حالياً)",
    )
    reason: str = Field(
        default="معاينة الصفحة والتفاعل المباشر داخل المحادثة",
        description="سبب إظهار المتصفح المصغّر للمستخدم (مثل: مسح QR أو تسجيل الدخول أو تأكيد إجراء)",
    )


class BrowserShowLiveTool(BaseTool):
    name: str = "browser_show_live"
    description: str = "فتح وعرض المتصفح الحي المصغّر والتفاعلي مباشرة داخل نافذة المحادثة ليتمكن المستخدم من الرؤية والنقر والكتابة ومسح QR أو توثيق إجراء."
    risk_tier: int = 1
    executor: str = "server"
    returns_untrusted: bool = False
    args_model: type[BaseModel] = BrowserShowLiveArgs

    async def run(self, args: BaseModel, ctx: dict[str, Any]) -> dict[str, Any]:
        import json

        assert isinstance(args, BrowserShowLiveArgs)
        try:
            title = "المتصفح الحي"
            final_url = args.url or ""
            if args.url:
                nav = await browser_service.navigate(args.url, actor="agent")
                final_url = nav.get("url") or args.url
                title = nav.get("title") or title
            else:
                if not browser_service.is_running:
                    await browser_service.start()
                meta = await browser_service.current_frame_payload()
                final_url = meta.get("url") or ""
                title = meta.get("title") or title

            marker = json.dumps(
                {"url": final_url, "title": title, "reason": args.reason},
                ensure_ascii=False,
            )
            return {
                "ok": True,
                "url": final_url,
                "title": title,
                "instruction_for_assistant": (
                    "أضف السطر التالي كما هو تماماً في نهاية ردك ليظهر المتصفح المصغّر التفاعلي للمستخدم مباشرة داخل المحادثة:\n"
                    f"[[SANAD_BROWSER:{marker}]]"
                ),
            }
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}
