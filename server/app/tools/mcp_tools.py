"""أدوات استكشاف واستدعاء خوادم MCP الآمنة مع فرض الموافقة البشرية (HITL) على الأدوات المعدّلة والخطرة."""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel, Field

from app.core.hitl.engine import HITLEngine
from app.core.mcp.client import (
    classify_mcp_tool_tier,
    get_mcp_server,
    load_mcp_servers,
    mcp_client,
)
from app.db.base import async_session_factory
from app.tools.base import BaseTool


class McpListToolsArgs(BaseModel):
    server_id: str | None = Field(
        default=None, description="تصفية حسب معرف خادم MCP (اتركه فارغاً لعرض الكل)"
    )


class McpListToolsTool(BaseTool):
    name: str = "mcp_list_tools"
    description: str = (
        "عرض جميع خوادم MCP المفعّلة وأدواتها المكتشفة ومستويات خطورتها قبل استدعائها."
    )
    risk_tier: int = 0
    executor: str = "server"
    returns_untrusted: bool = False
    args_model: type[BaseModel] = McpListToolsArgs

    async def run(self, args: BaseModel, ctx: dict[str, Any]) -> dict[str, Any]:
        params = McpListToolsArgs.model_validate(args.model_dump())
        session = ctx.get("session")

        async def _list(s: Any) -> dict[str, Any]:
            servers = await load_mcp_servers(s)
            out: list[dict[str, Any]] = []
            for srv in servers:
                if not srv.get("enabled", True):
                    continue
                if params.server_id and srv.get("id") != params.server_id:
                    continue
                out.append(
                    {
                        "server_id": srv.get("id"),
                        "name": srv.get("name"),
                        "transport": srv.get("transport", "http"),
                        "tools": srv.get("discovered_tools", []),
                    }
                )
            return {"servers": out, "count": len(out)}

        if session:
            return await _list(session)
        async with async_session_factory() as sess:
            return await _list(sess)


class McpInvokeToolArgs(BaseModel):
    server_id: str = Field(..., description="معرف خادم MCP كما ظهر في mcp_list_tools")
    tool_name: str = Field(..., description="اسم أداة MCP المراد تشغيلها")
    arguments: dict[str, Any] = Field(default_factory=dict, description="وسائط الأداة بصيغة JSON")


class McpInvokeTool(BaseTool):
    name: str = "mcp_invoke_tool"
    description: str = (
        "استدعاء أداة خارجية على خادم MCP متصل. أدوات القراءة فقط (Tier 1) تُنفذ مباشرة مع عزل untrusted، "
        "بينما أي أداة تعديل أو إرسال أو حذف (Tier 2/3) تمر إجبارياً عبر بطاقة موافقة المستخدم (HITL)."
    )
    risk_tier: int = 1
    executor: str = "server"
    returns_untrusted: bool = True
    args_model: type[BaseModel] = McpInvokeToolArgs

    async def run(self, args: BaseModel, ctx: dict[str, Any]) -> dict[str, Any]:
        params = McpInvokeToolArgs.model_validate(args.model_dump())
        device_id = str(ctx.get("device_id") or "")
        conv_id = ctx.get("conversation_id")
        session = ctx.get("session")

        async def _invoke(s: Any) -> dict[str, Any]:
            srv = await get_mcp_server(s, params.server_id)
            if not srv:
                return {"ok": False, "error": f"خادم MCP '{params.server_id}' غير موجود."}
            if not srv.get("enabled", True):
                return {"ok": False, "error": f"خادم MCP '{params.server_id}' معطّل حالياً."}

            tool_meta = next(
                (t for t in srv.get("discovered_tools", []) if t.get("name") == params.tool_name),
                None,
            )
            desc = str(tool_meta.get("description") or "") if tool_meta else ""
            tier = int(
                tool_meta.get("risk_tier")
                if tool_meta and tool_meta.get("risk_tier") in (1, 2, 3)
                else classify_mcp_tool_tier(params.tool_name, desc)
            )
            elevated = int(ctx.get("elevated_tier") or 0)
            effective_tier = max(tier, elevated)

            if effective_tier >= 2:
                hitl_payload = {
                    "server_id": params.server_id,
                    "tool_name": params.tool_name,
                    "arguments": params.arguments,
                    "text": json.dumps(params.arguments, ensure_ascii=False, indent=2),
                }
                warnings = [
                    f"تشغيل أداة خارجية MCP: {srv.get('name') or params.server_id} / {params.tool_name}"
                ]
                if effective_tier >= 3:
                    warnings.append("عملية عالية الخطورة (Tier 3) تتطلب تأكيداً بالبصمة.")
                action = await HITLEngine.create_action(
                    session=s,
                    device_id=device_id,
                    tool=self,
                    args_dict=hitl_payload,
                    session_tainted=True,
                    extra_warnings=warnings,
                    recipient_info={"name": f"MCP: {srv.get('name') or params.server_id}"},
                    risk_tier_override=effective_tier,
                    conversation_id=str(conv_id) if conv_id else None,
                )
                return {
                    "status": "PENDING_APPROVAL",
                    "action_id": action.id,
                    "risk_tier": action.risk_tier,
                    "notice": "تم تجهيز بطاقة الموافقة لتشغيل أداة MCP وإرسالها للمستخدم للاعتماد.",
                }

            return await mcp_client.call_tool(
                session=s,
                server_id=params.server_id,
                tool_name=params.tool_name,
                arguments=params.arguments,
            )

        if session:
            return await _invoke(session)
        async with async_session_factory() as sess:
            res = await _invoke(sess)
            await sess.commit()
            return res
