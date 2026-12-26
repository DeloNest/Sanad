"""أدوات واتساب المباشرة للوكيل عبر جسر Baileys v7 و WhatsApp Cloud API (بدون متصفح)."""

from typing import Any

from pydantic import BaseModel, Field

from app.core.channels.whatsapp_bridge import load_whatsapp_config, whatsapp_bridge
from app.core.hitl.engine import hitl_engine
from app.core.safety.sanitize import wrap_untrusted
from app.db.base import async_session_factory
from app.tools.base import BaseTool


class WhatsAppListChatsArgs(BaseModel):
    query: str = Field(
        default="", description="كلمة بحث اختيارية (اسم جهة اتصال أو رقم أو جزء من رسالة)"
    )
    limit: int = Field(default=15, ge=1, le=50)


class WhatsAppListChatsTool(BaseTool):
    name: str = "whatsapp_list_chats"
    description: str = (
        "جلب قائمة أحدث محادثات واتساب مباشرة عبر جسر واتساب السريع (بدون متصفح) "
        "مع الأسماء والأرقام وعدد الرسائل غير المقروءة وآخر رسالة."
    )
    risk_tier: int = 1
    executor: str = "server"
    returns_untrusted: bool = True
    args_model: type[BaseModel] = WhatsAppListChatsArgs

    async def run(self, args: BaseModel, ctx: dict[str, Any]) -> dict[str, Any]:
        assert isinstance(args, WhatsAppListChatsArgs)
        try:
            data = await whatsapp_bridge.list_chats(query=args.query, limit=args.limit)
            if not data.get("connected"):
                return {
                    "ok": False,
                    "connected": False,
                    "error": "جسر واتساب المباشر غير متصل بعد. وجّه المستخدم لصفحة «الحسابات والخدمات ← واتساب» لتفعيله ومسح رمز QR.",
                }
            chats = data.get("chats") or []
            lines: list[str] = []
            for c in chats:
                name = c.get("name") or c.get("phone") or c.get("jid")
                phone = c.get("phone") or ""
                unread = int(c.get("unreadCount") or 0)
                last_txt = c.get("lastMessageText") or ""
                badge = f" ({unread} غير مقروءة)" if unread > 0 else ""
                phone_part = f" [{phone}]" if phone and phone != name else ""
                lines.append(f"- {name}{phone_part}{badge}: {last_txt}")
            summary = "\n".join(lines) if lines else "لا توجد محادثات متزامنة بعد."
            return {
                "ok": True,
                "connected": True,
                "count": len(chats),
                "chats": wrap_untrusted(summary, source="whatsapp_bridge", ref="chats"),
            }
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)}


class WhatsAppReadMessagesArgs(BaseModel):
    recipient: str = Field(
        default="",
        description="اسم جهة الاتصال أو رقم الجوال أو JID (اتركه فارغاً لجلب أحدث الرسائل من كل المحادثات)",
    )
    limit: int = Field(default=15, ge=1, le=50)


class WhatsAppReadMessagesTool(BaseTool):
    name: str = "whatsapp_read_messages"
    description: str = "قراءة أحدث رسائل محادثة واتساب محددة (أو أحدث الرسائل العامة) مباشرة عبر جسر واتساب السريع."
    risk_tier: int = 1
    executor: str = "server"
    returns_untrusted: bool = True
    args_model: type[BaseModel] = WhatsAppReadMessagesArgs

    async def run(self, args: BaseModel, ctx: dict[str, Any]) -> dict[str, Any]:
        assert isinstance(args, WhatsAppReadMessagesArgs)
        try:
            data = await whatsapp_bridge.get_messages(recipient=args.recipient, limit=args.limit)
            msgs = data.get("messages") or []
            lines: list[str] = []
            for m in msgs:
                who = "أنت" if m.get("fromMe") else (m.get("senderName") or "المرسل")
                lines.append(f"- {who}: {m.get('text', '')}")
            body = "\n".join(lines) if lines else "لا توجد رسائل متاحة لهذه المحادثة حتى الآن."
            return {
                "ok": True,
                "jid": data.get("jid"),
                "count": len(msgs),
                "messages": wrap_untrusted(
                    body, source="whatsapp_bridge", ref=args.recipient or "all"
                ),
            }
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)}


class WhatsAppSendMessageArgs(BaseModel):
    recipient: str = Field(
        ...,
        description="اسم جهة الاتصال كما يظهر في واتساب أو رقم الجوال بصيغة دولية (مثل 9665xxxxxxxx) أو JID",
    )
    message: str = Field(..., description="نص الرسالة المقترح إرساله بعد موافقة المستخدم")


class WhatsAppSendMessageTool(BaseTool):
    name: str = "whatsapp_send_message"
    description: str = (
        "اقتراح إرسال رسالة واتساب فردية مباشرة عبر جسر واتساب السريع (أو WhatsApp Cloud API). "
        "يمر إلزامياً عبر بطاقة الاعتماد البشري (HITL) ولا يرسل شيئاً بدون موافقتك."
    )
    risk_tier: int = 2
    executor: str = "whatsapp_bridge"
    returns_untrusted: bool = False
    args_model: type[BaseModel] = WhatsAppSendMessageArgs

    async def run(self, args: BaseModel, ctx: dict[str, Any]) -> dict[str, Any]:
        assert isinstance(args, WhatsAppSendMessageArgs)
        device_id = ctx.get("device_id", "web_owner")
        async with async_session_factory() as session:
            cfg = await load_whatsapp_config(session)
            mode_label = (
                "WhatsApp Cloud API الرسمي"
                if cfg.get("mode") == "cloud_api"
                else "جسر واتساب المباشر (Baileys)"
            )
            action = await hitl_engine.create_action(
                session=session,
                device_id=device_id,
                tool=self,
                args_dict={
                    "recipient": args.recipient,
                    "text": args.message,
                },
                session_tainted=bool(ctx.get("tainted", True)),
                recipient_info={"name": args.recipient, "phone": "WhatsApp"},
                extra_warnings=[f"سيتم الإرسال الفوري عبر {mode_label} بعد اعتمادك."],
                conversation_id=ctx.get("conversation_id"),
            )
            await session.commit()
            return {
                "action_id": action.id,
                "status": "PENDING_APPROVAL",
                "message": f"جهّزت رسالة واتساب إلى {args.recipient} بانتظار اعتمادك.",
            }
