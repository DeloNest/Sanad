"""سجل الأدوات بالتحميل الكسول (Lazy-Loaded Tool Registry) لتقليص زمن الإقلاع وحمل الـ Tokens."""

import os
import sys
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, Field

from app.tools.base import BaseTool


class MockT2Args(BaseModel):
    """مدخلات أداة المراسلة الخارجية الاختبارية (Tier 2 - للاختبارات فقط)."""

    recipient: str = Field(..., description="اسم أو معرف المستلم")
    message: str = Field(..., description="نص الرسالة المراد إرسالها بعد موافقة المستخدم")


class MockT2Tool(BaseTool):
    """أداة اختبارية لمحاكاة إرسال رسالة خارجية (Tier 2, Executor: Device)."""

    name = "mock_t2"
    description = "اقتراح إرسال رسالة خارجية للطرف الآخر بعد اعتماد المستخدم (Tier 2)."
    args_model = MockT2Args
    risk_tier = 2
    executor = "device"
    returns_untrusted = False

    async def run(self, args: BaseModel, ctx: dict[str, Any]) -> dict[str, Any]:
        data = args.model_dump()
        return {
            "action_kind": "mock_send_message",
            "preview_title": f"إرسال رسالة إلى {data.get('recipient')}",
            "text": data.get("message"),
            "recipient": data.get("recipient"),
        }


class MockT3Args(BaseModel):
    """مدخلات إجراء عالي الخطورة اختباري (Tier 3 - للاختبارات فقط)."""

    target: str = Field(..., description="الهدف أو الحساب الخارجي المعني")
    action_detail: str = Field(..., description="تفاصيل الإجراء الحساس")


class MockT3Tool(BaseTool):
    """أداة اختبارية لمحاكاة إجراء حساس يتطلب بصمة (Tier 3, Executor: Server)."""

    name = "mock_t3"
    description = "طلب تنفيذ إجراء حساس خارج النظام يتطلب اعتماداً صريحاً بالبصمة (Tier 3)."
    args_model = MockT3Args
    risk_tier = 3
    executor = "server"
    returns_untrusted = False

    async def run(self, args: BaseModel, ctx: dict[str, Any]) -> dict[str, Any]:
        data = args.model_dump()
        return {
            "action_kind": "mock_critical_action",
            "preview_title": f"إجراء عالي الخطورة على {data.get('target')}",
            "text": data.get("action_detail"),
            "target": data.get("target"),
        }


# خريطة فئات الأدوات لتحميلها عند الحاجة فقط (لا تُستورد المكتبات الثقيلة مثل docx/openpyxl عند الإقلاع)
TOOL_CATEGORIES: dict[str, tuple[str, ...]] = {
    "inbox": (
        "search_inbox",
        "get_recent_messages",
        "get_thread",
        "get_event",
        "whatsapp_list_chats",
        "whatsapp_read_messages",
    ),
    "reply": ("propose_reply", "whatsapp_send_message"),
    "briefing": ("get_daily_briefing",),
    "reminders": ("schedule_reminder", "schedule_routine", "schedule_message", "todo_create"),
    "documents": ("read_document", "generate_document", "search_knowledge"),
    "calendar": ("calendar_list", "calendar_create"),
    "email": (
        "email_list_recent",
        "email_search",
        "email_read",
        "email_send",
    ),
    "memory": ("remember", "search_memory", "propose_skill", "search_knowledge"),
    "mcp": ("mcp_list_tools", "mcp_invoke_tool"),
    "browser": (
        "browser_open",
        "browser_read",
        "browser_interact",
        "browser_show_live",
        "browser_send_message",
        "request_service_signin",
        "web_search",
    ),
    "jobs": ("jobs_search", "jobs_news", "linkedin_apply_assist"),
}


def _is_test_env() -> bool:
    return "PYTEST_CURRENT_TEST" in os.environ or "pytest" in sys.modules


def _build_lazy_factories() -> dict[str, Callable[[], BaseTool]]:
    """مصانع كسولة لكل أداة؛ لا تُستورد ملفاتها إلا عند أول طلب فعلي."""

    def _inbox_search() -> BaseTool:
        from app.tools.inbox import SearchInboxTool

        return SearchInboxTool()

    def _inbox_recent() -> BaseTool:
        from app.tools.inbox import GetRecentMessagesTool

        return GetRecentMessagesTool()

    def _inbox_thread() -> BaseTool:
        from app.tools.inbox import GetThreadTool

        return GetThreadTool()

    def _inbox_event() -> BaseTool:
        from app.tools.inbox import GetEventTool

        return GetEventTool()

    def _read_doc() -> BaseTool:
        from app.tools.inbox import ReadDocumentTool

        return ReadDocumentTool()

    def _briefing() -> BaseTool:
        from app.tools.briefing import GetDailyBriefingTool

        return GetDailyBriefingTool()

    def _remember() -> BaseTool:
        from app.tools.memory import RememberTool

        return RememberTool()

    def _search_mem() -> BaseTool:
        from app.tools.memory import SearchMemoryTool

        return SearchMemoryTool()

    def _propose_reply() -> BaseTool:
        from app.tools.reply import ProposeReplyTool

        return ProposeReplyTool()

    def _sched_reminder() -> BaseTool:
        from app.tools.reminders import ScheduleReminderTool

        return ScheduleReminderTool()

    def _sched_message() -> BaseTool:
        from app.tools.reminders import ScheduleMessageTool

        return ScheduleMessageTool()

    def _todo_create() -> BaseTool:
        from app.tools.reminders import TodoCreateTool

        return TodoCreateTool()

    def _gen_doc() -> BaseTool:
        from app.tools.office.tool import GenerateDocumentTool

        return GenerateDocumentTool()

    def _cal_list() -> BaseTool:
        from app.tools.calendar import CalendarListTool

        return CalendarListTool()

    def _cal_create() -> BaseTool:
        from app.tools.calendar import CalendarCreateTool

        return CalendarCreateTool()

    def _gmail_search() -> BaseTool:
        from app.tools.email import GmailSearchTool

        return GmailSearchTool()

    def _gmail_draft() -> BaseTool:
        from app.tools.email import GmailCreateDraftTool

        return GmailCreateDraftTool()

    def _gmail_send() -> BaseTool:
        from app.tools.email import GmailSendTool

        return GmailSendTool()

    def _email_list() -> BaseTool:
        from app.tools.email_multi import EmailListRecentTool

        return EmailListRecentTool()

    def _email_search() -> BaseTool:
        from app.tools.email_multi import EmailSearchTool

        return EmailSearchTool()

    def _email_read() -> BaseTool:
        from app.tools.email_multi import EmailReadTool

        return EmailReadTool()

    def _email_send() -> BaseTool:
        from app.tools.email_multi import EmailSendTool

        return EmailSendTool()

    def _browser_open() -> BaseTool:
        from app.tools.browser_tools import BrowserOpenTool

        return BrowserOpenTool()

    def _browser_read() -> BaseTool:
        from app.tools.browser_tools import BrowserReadTool

        return BrowserReadTool()

    def _browser_interact() -> BaseTool:
        from app.tools.browser_tools import BrowserInteractTool

        return BrowserInteractTool()

    def _browser_show_live() -> BaseTool:
        from app.tools.browser_tools import BrowserShowLiveTool

        return BrowserShowLiveTool()

    def _browser_send() -> BaseTool:
        from app.tools.browser_tools import BrowserSendMessageTool

        return BrowserSendMessageTool()

    def _req_signin() -> BaseTool:
        from app.tools.browser_tools import RequestServiceSignInTool

        return RequestServiceSignInTool()

    def _web_search() -> BaseTool:
        from app.tools.web_search import WebSearchTool

        return WebSearchTool()

    def _jobs_search() -> BaseTool:
        from app.tools.jobs import JobsSearchTool

        return JobsSearchTool()

    def _jobs_news() -> BaseTool:
        from app.tools.jobs import JobsNewsTool

        return JobsNewsTool()

    def _linkedin_apply() -> BaseTool:
        from app.tools.jobs import LinkedInApplyAssistTool

        return LinkedInApplyAssistTool()

    def _wa_list_chats() -> BaseTool:
        from app.tools.whatsapp_tools import WhatsAppListChatsTool

        return WhatsAppListChatsTool()

    def _wa_read_msgs() -> BaseTool:
        from app.tools.whatsapp_tools import WhatsAppReadMessagesTool

        return WhatsAppReadMessagesTool()

    def _wa_send_msg() -> BaseTool:
        from app.tools.whatsapp_tools import WhatsAppSendMessageTool

        return WhatsAppSendMessageTool()

    def _sched_routine() -> BaseTool:
        from app.tools.routines import ScheduleRoutineTool

        return ScheduleRoutineTool()

    def _propose_skill() -> BaseTool:
        from app.tools.routines import ProposeSkillTool

        return ProposeSkillTool()

    def _search_knowledge() -> BaseTool:
        from app.tools.knowledge import SearchKnowledgeTool

        return SearchKnowledgeTool()

    def _mcp_list_tools() -> BaseTool:
        from app.tools.mcp_tools import McpListToolsTool

        return McpListToolsTool()

    def _mcp_invoke_tool() -> BaseTool:
        from app.tools.mcp_tools import McpInvokeTool

        return McpInvokeTool()

    return {
        "search_inbox": _inbox_search,
        "get_recent_messages": _inbox_recent,
        "get_thread": _inbox_thread,
        "get_event": _inbox_event,
        "read_document": _read_doc,
        "get_daily_briefing": _briefing,
        "remember": _remember,
        "search_memory": _search_mem,
        "propose_reply": _propose_reply,
        "schedule_reminder": _sched_reminder,
        "schedule_message": _sched_message,
        "todo_create": _todo_create,
        "generate_document": _gen_doc,
        "calendar_list": _cal_list,
        "calendar_create": _cal_create,
        "gmail_search": _gmail_search,
        "gmail_create_draft": _gmail_draft,
        "gmail_send": _gmail_send,
        "email_list_recent": _email_list,
        "email_search": _email_search,
        "email_read": _email_read,
        "email_send": _email_send,
        "browser_open": _browser_open,
        "browser_read": _browser_read,
        "browser_interact": _browser_interact,
        "browser_show_live": _browser_show_live,
        "browser_send_message": _browser_send,
        "request_service_signin": _req_signin,
        "web_search": _web_search,
        "jobs_search": _jobs_search,
        "jobs_news": _jobs_news,
        "linkedin_apply_assist": _linkedin_apply,
        "whatsapp_list_chats": _wa_list_chats,
        "whatsapp_read_messages": _wa_read_msgs,
        "whatsapp_send_message": _wa_send_msg,
        "schedule_routine": _sched_routine,
        "propose_skill": _propose_skill,
        "search_knowledge": _search_knowledge,
        "mcp_list_tools": _mcp_list_tools,
        "mcp_invoke_tool": _mcp_invoke_tool,
    }


class ToolRegistry:
    """سجل مركزي بالتحميل الكسول لجميع الأدوات الحقيقية (دون أدوات mock في الإنتاج)."""

    def __init__(self) -> None:
        self._tools: dict[str, BaseTool] = {}
        self._factories: dict[str, Callable[[], BaseTool]] = _build_lazy_factories()

    def register(self, tool: BaseTool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> BaseTool | None:
        if name in self._tools:
            return self._tools[name]
        if name in self._factories:
            tool = self._factories[name]()
            self._tools[name] = tool
            return tool
        # إتاحة أدوات الاختبار فقط في بيئة pytest للتوافق مع اختبارات الأمان
        if _is_test_env():
            if name == "mock_t2":
                self._tools[name] = MockT2Tool()
                return self._tools[name]
            if name == "mock_t3":
                self._tools[name] = MockT3Tool()
                return self._tools[name]
        return None

    def get_by_categories(self, categories: set[str]) -> list[BaseTool]:
        """تحميل وإرجاع الأدوات المنتمية للفئات المطلوبة فقط."""
        selected_names: list[str] = []
        seen: set[str] = set()
        for cat in sorted(categories):
            for name in TOOL_CATEGORIES.get(cat, ()):
                if name not in seen:
                    seen.add(name)
                    selected_names.append(name)

        result: list[BaseTool] = []
        for name in selected_names:
            tool = self.get(name)
            if tool is not None:
                result.append(tool)
        return result

    def list_tools(self, include_mocks: bool = False) -> list[BaseTool]:
        """إرجاع جميع الأدوات الحقيقية المسجلة (تُحمّل عند الطلب)."""
        tools: list[BaseTool] = []
        for name in self._factories:
            t = self.get(name)
            if t is not None:
                tools.append(t)
        # أي أدوات إضافية سُجّلت يدوياً
        for name, t in self._tools.items():
            if name not in self._factories and (include_mocks or not name.startswith("mock_")):
                tools.append(t)
        return tools

    def get_openai_tools(self, categories: set[str] | None = None) -> list[dict[str, Any]]:
        if categories is not None:
            return [tool.to_openai_tool() for tool in self.get_by_categories(categories)]
        return [tool.to_openai_tool() for tool in self.list_tools()]


tool_registry = ToolRegistry()
