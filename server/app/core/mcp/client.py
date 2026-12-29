"""عميل Model Context Protocol (MCP) الآمن (HTTP JSON-RPC + Stdio) مع تصنيف المخاطر وحماية SSRF."""

from __future__ import annotations

import asyncio
import json
import re
import uuid
from datetime import UTC, datetime
from typing import Any

import httpx
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.safety.sandbox import SecretVault, validate_outbound_url_async
from app.core.safety.sanitize import wrap_untrusted
from app.db.models import EncryptedSecret, Setting

MCP_SERVERS_SETTING_KEY = "sanad_mcp_servers_v1"

_READ_ONLY_PREFIXES = (
    "get_",
    "list_",
    "read_",
    "search_",
    "query_",
    "fetch_",
    "find_",
    "describe_",
    "show_",
    "check_",
)
_DESTRUCTIVE_KEYWORDS = (
    "delete",
    "remove",
    "drop",
    "purge",
    "destroy",
    "transfer",
    "pay",
    "revoke",
)
_MUTATING_KEYWORDS = (
    "write",
    "create",
    "update",
    "send",
    "post",
    "exec",
    "run",
    "modify",
    "put",
    "patch",
    "append",
    "upload",
    "submit",
    "invite",
)
_SHELL_META_RE = re.compile(r"[;&|`$><]")


def classify_mcp_tool_tier(tool_name: str, description: str = "") -> int:
    """تصنيف خطورة أداة MCP حتمياً خارج النموذج (Tier 1 قراءة، Tier 2 تعديل/إرسال، Tier 3 حذف/مالي)."""
    low_name = tool_name.strip().lower()
    combined = f"{low_name} {description.strip().lower()}"

    if any(re.search(rf"\b{kw}", combined) or kw in low_name for kw in _DESTRUCTIVE_KEYWORDS):
        return 3

    is_read_prefix = low_name.startswith(_READ_ONLY_PREFIXES)
    has_mutating = any(
        re.search(rf"\b{kw}", low_name) or f"_{kw}" in low_name for kw in _MUTATING_KEYWORDS
    )
    if is_read_prefix and not has_mutating:
        return 1

    return 2


def _secret_name(server_id: str) -> str:
    return f"mcp.{server_id}.token"


async def load_mcp_servers(session: AsyncSession) -> list[dict[str, Any]]:
    row = await session.scalar(select(Setting).where(Setting.key == MCP_SERVERS_SETTING_KEY))
    if not row or not row.value_json:
        return []
    try:
        data = json.loads(row.value_json)
        return data if isinstance(data, list) else []
    except Exception:  # noqa: BLE001
        return []


async def save_mcp_servers(session: AsyncSession, servers: list[dict[str, Any]]) -> None:
    now_iso = datetime.now(UTC).isoformat()
    raw = json.dumps(servers, ensure_ascii=False)
    row = await session.scalar(select(Setting).where(Setting.key == MCP_SERVERS_SETTING_KEY))
    if row:
        row.value_json = raw
        row.updated_at = now_iso
    else:
        session.add(Setting(key=MCP_SERVERS_SETTING_KEY, value_json=raw, updated_at=now_iso))
    await session.flush()


async def get_mcp_server(session: AsyncSession, server_id: str) -> dict[str, Any] | None:
    for srv in await load_mcp_servers(session):
        if srv.get("id") == server_id:
            return srv
    return None


async def delete_mcp_server(session: AsyncSession, server_id: str) -> bool:
    servers = await load_mcp_servers(session)
    filtered = [s for s in servers if s.get("id") != server_id]
    if len(filtered) == len(servers):
        return False
    await save_mcp_servers(session, filtered)
    await session.execute(
        delete(EncryptedSecret).where(EncryptedSecret.name == _secret_name(server_id))
    )
    await session.flush()
    return True


def _parse_jsonrpc_response(text: str, content_type: str) -> dict[str, Any]:
    """تحليل رد JSON-RPC سواء كان JSON مباشراً أو مؤطراً بصيغة SSE."""
    if (
        "text/event-stream" in content_type.lower()
        or text.lstrip().startswith("event:")
        or text.lstrip().startswith("data:")
    ):
        for line in text.splitlines():
            line = line.strip()
            if line.startswith("data:"):
                payload = line[5:].strip()
                if payload and payload != "[DONE]":
                    parsed = json.loads(payload)
                    if isinstance(parsed, dict) and ("result" in parsed or "error" in parsed):
                        return parsed
        raise RuntimeError("لم يتم العثور على حمولة JSON-RPC صالحة داخل استجابة SSE من خادم MCP.")
    parsed = json.loads(text)
    if not isinstance(parsed, dict):
        raise RuntimeError("استجابة غير صالحة من خادم MCP.")
    return parsed


def _extract_mcp_result_text(result: dict[str, Any]) -> str:
    content = result.get("content")
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, dict):
                if block.get("type") == "text":
                    parts.append(str(block.get("text", "")))
                else:
                    parts.append(json.dumps(block, ensure_ascii=False))
            else:
                parts.append(str(block))
        return "\n".join(p for p in parts if p).strip()
    return json.dumps(result, ensure_ascii=False)


class MCPClient:
    """عميل موحد لخوادم MCP عبر HTTP Streamable/JSON-RPC أو Stdio المعزول."""

    async def _http_rpc(
        self,
        session: AsyncSession,
        server: dict[str, Any],
        method: str,
        params: dict[str, Any] | None = None,
        timeout_s: float = 20.0,
    ) -> dict[str, Any]:
        url = str(server.get("url") or "").strip()
        if not url:
            raise ValueError("عنوان خادم MCP غير محدد.")
        allow_local = bool(server.get("allow_local", False))
        ok, reason = await validate_outbound_url_async(url, allow_local_llm=allow_local)
        if not ok:
            raise PermissionError(f"SSRF Blocked for MCP server: {reason}")

        headers: dict[str, str] = {
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
        }
        token = await SecretVault.get_secret(session, _secret_name(str(server.get("id", ""))))
        if token:
            headers["Authorization"] = f"Bearer {token}"

        payload: dict[str, Any] = {
            "jsonrpc": "2.0",
            "id": uuid.uuid4().hex[:8],
            "method": method,
        }
        if params is not None:
            payload["params"] = params

        async with httpx.AsyncClient(timeout=timeout_s, follow_redirects=False) as client:
            resp = await client.post(url, headers=headers, json=payload)
            if resp.status_code >= 400:
                raise RuntimeError(f"خادم MCP أعاد رمز HTTP {resp.status_code}")
            data = _parse_jsonrpc_response(resp.text, resp.headers.get("content-type", ""))
            if "error" in data and data["error"]:
                err = data["error"]
                msg = err.get("message") if isinstance(err, dict) else str(err)
                raise RuntimeError(f"خطأ MCP ({method}): {msg}")
            result = data.get("result")
            return result if isinstance(result, dict) else {"value": result}

    async def _stdio_rpc(
        self,
        server: dict[str, Any],
        method: str,
        params: dict[str, Any] | None = None,
        timeout_s: float = 20.0,
    ) -> dict[str, Any]:
        command = str(server.get("command") or "").strip()
        raw_args = server.get("args") or []
        if not command or _SHELL_META_RE.search(command):
            raise ValueError("أمر تشغيل MCP stdio غير صالح أو يحتوي رموزاً غير مسموحة.")
        args = [str(a) for a in raw_args if isinstance(a, (str, int, float))]
        if any(_SHELL_META_RE.search(a) for a in args):
            raise ValueError("وسائط أمر MCP stdio تحتوي رموزاً غير مسموحة.")

        proc = await asyncio.create_subprocess_exec(
            command,
            *args,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            assert proc.stdin is not None and proc.stdout is not None
            init_req = {
                "jsonrpc": "2.0",
                "id": "init_1",
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "sanad", "version": "4.5.0"},
                },
            }
            rpc_req: dict[str, Any] = {
                "jsonrpc": "2.0",
                "id": "call_1",
                "method": method,
            }
            if params is not None:
                rpc_req["params"] = params

            wire = (json.dumps(init_req) + "\n" + json.dumps(rpc_req) + "\n").encode("utf-8")
            proc.stdin.write(wire)
            await proc.stdin.drain()
            proc.stdin.close()

            deadline = asyncio.get_running_loop().time() + timeout_s
            while True:
                remaining = deadline - asyncio.get_running_loop().time()
                if remaining <= 0:
                    raise TimeoutError(f"انتهت مهلة خادم MCP stdio ({timeout_s}s)")
                line = await asyncio.wait_for(proc.stdout.readline(), timeout=remaining)
                if not line:
                    break
                decoded = line.decode("utf-8", errors="replace").strip()
                if not decoded:
                    continue
                try:
                    data = json.loads(decoded)
                except Exception:  # noqa: BLE001
                    continue
                if isinstance(data, dict) and data.get("id") == "call_1":
                    if "error" in data and data["error"]:
                        err = data["error"]
                        msg = err.get("message") if isinstance(err, dict) else str(err)
                        raise RuntimeError(f"خطأ MCP ({method}): {msg}")
                    result = data.get("result")
                    return result if isinstance(result, dict) else {"value": result}
            raise RuntimeError("أغلق خادم MCP stdio الاتصال قبل إرجاع النتيجة.")
        finally:
            if proc.returncode is None:
                try:
                    proc.kill()
                    await proc.wait()
                except Exception:  # noqa: BLE001
                    pass

    async def discover_tools(
        self,
        session: AsyncSession,
        server_id: str,
    ) -> list[dict[str, Any]]:
        servers = await load_mcp_servers(session)
        target = next((s for s in servers if s.get("id") == server_id), None)
        if not target:
            raise ValueError(f"خادم MCP '{server_id}' غير موجود.")

        transport = str(target.get("transport", "http")).lower()
        if transport == "stdio":
            res = await self._stdio_rpc(target, "tools/list", {})
        else:
            res = await self._http_rpc(session, target, "tools/list", {})

        raw_tools = res.get("tools") or []
        discovered: list[dict[str, Any]] = []
        for t in raw_tools:
            if not isinstance(t, dict) or not t.get("name"):
                continue
            name = str(t["name"])
            desc = str(t.get("description") or "")
            schema = (
                t.get("inputSchema")
                if isinstance(t.get("inputSchema"), dict)
                else {"type": "object"}
            )
            discovered.append(
                {
                    "name": name,
                    "description": desc,
                    "inputSchema": schema,
                    "risk_tier": classify_mcp_tool_tier(name, desc),
                }
            )

        target["discovered_tools"] = discovered
        target["last_sync_at"] = datetime.now(UTC).isoformat()
        await save_mcp_servers(session, servers)
        return discovered

    async def call_tool(
        self,
        session: AsyncSession,
        server_id: str,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> dict[str, Any]:
        server = await get_mcp_server(session, server_id)
        if not server:
            raise ValueError(f"خادم MCP '{server_id}' غير موجود.")
        if not server.get("enabled", True):
            raise PermissionError(f"خادم MCP '{server_id}' معطّل حالياً.")

        transport = str(server.get("transport", "http")).lower()
        params = {"name": tool_name, "arguments": arguments}
        if transport == "stdio":
            res = await self._stdio_rpc(server, "tools/call", params)
        else:
            res = await self._http_rpc(session, server, "tools/call", params)

        raw_text = _extract_mcp_result_text(res)
        return {
            "ok": not bool(res.get("isError", False)),
            "server_id": server_id,
            "tool_name": tool_name,
            "output": wrap_untrusted(raw_text, source=f"mcp:{server_id}", ref=tool_name),
        }


mcp_client = MCPClient()
