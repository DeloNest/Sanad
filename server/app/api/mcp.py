"""نقاط نهاية إدارة خوادم Model Context Protocol (MCP) واكتشاف أدواتها."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.security import require_web_auth
from app.core.audit import append_audit_log
from app.core.mcp.client import (
    _secret_name,
    delete_mcp_server,
    load_mcp_servers,
    mcp_client,
    save_mcp_servers,
)
from app.core.safety.sandbox import SecretVault, validate_outbound_url_async
from app.db.base import get_db_session

router = APIRouter(prefix="/v1/mcp", tags=["mcp"])


class McpServerUpsertRequest(BaseModel):
    id: str | None = None
    name: str = Field(..., min_length=2, max_length=100)
    transport: Literal["http", "stdio"] = "http"
    url: str = ""
    command: str = ""
    args: list[str] = Field(default_factory=list)
    token: str | None = None
    allow_local: bool = False
    enabled: bool = True


async def _sanitize_server(session: AsyncSession, srv: dict[str, Any]) -> dict[str, Any]:
    sid = str(srv.get("id", ""))
    has_token = bool(await SecretVault.get_secret(session, _secret_name(sid)))
    return {
        "id": sid,
        "name": srv.get("name", ""),
        "transport": srv.get("transport", "http"),
        "url": srv.get("url", ""),
        "command": srv.get("command", ""),
        "args": srv.get("args", []),
        "allow_local": bool(srv.get("allow_local", False)),
        "enabled": bool(srv.get("enabled", True)),
        "has_token": has_token,
        "discovered_tools": srv.get("discovered_tools", []),
        "last_sync_at": srv.get("last_sync_at"),
    }


@router.get("/servers")
async def list_mcp_servers(
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    servers = await load_mcp_servers(session)
    return [await _sanitize_server(session, s) for s in servers]


@router.post("/servers", status_code=status.HTTP_201_CREATED)
async def upsert_mcp_server(
    req: McpServerUpsertRequest,
    actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    if req.transport == "http":
        if not req.url.strip():
            raise HTTPException(status_code=400, detail="يجب إدخال عنوان URL لخادم HTTP MCP.")
        ok, reason = await validate_outbound_url_async(
            req.url.strip(), allow_local_llm=req.allow_local
        )
        if not ok:
            raise HTTPException(status_code=403, detail=reason)
    elif not req.command.strip():
        raise HTTPException(status_code=400, detail="يجب تحديد أمر التشغيل لخادم Stdio MCP.")

    servers = await load_mcp_servers(session)
    server_id = (req.id or "").strip() or f"mcp_{uuid.uuid4().hex[:10]}"
    existing = next((s for s in servers if s.get("id") == server_id), None)

    record: dict[str, Any] = {
        "id": server_id,
        "name": req.name.strip(),
        "transport": req.transport,
        "url": req.url.strip(),
        "command": req.command.strip(),
        "args": [str(a) for a in req.args],
        "allow_local": req.allow_local,
        "enabled": req.enabled,
        "discovered_tools": existing.get("discovered_tools", []) if existing else [],
        "last_sync_at": existing.get("last_sync_at") if existing else None,
    }

    if existing:
        idx = servers.index(existing)
        servers[idx] = record
    else:
        servers.append(record)

    await save_mcp_servers(session, servers)

    if req.token and req.token.strip():
        await SecretVault.set_secret(session, _secret_name(server_id), req.token.strip())

    await append_audit_log(
        session=session,
        actor=actor,
        event="mcp_server_saved",
        ref_id=server_id,
        details={"transport": req.transport, "enabled": req.enabled},
    )
    await session.commit()
    return await _sanitize_server(session, record)


@router.delete("/servers/{server_id}")
async def remove_mcp_server(
    server_id: str,
    actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    deleted = await delete_mcp_server(session, server_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="خادم MCP غير موجود.")
    await append_audit_log(
        session=session,
        actor=actor,
        event="mcp_server_deleted",
        ref_id=server_id,
    )
    await session.commit()
    return {"ok": True, "deleted": server_id}


@router.post("/servers/{server_id}/discover")
async def discover_mcp_server_tools(
    server_id: str,
    actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    try:
        tools = await mcp_client.discover_tools(session, server_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e)) from e
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"تعذر اكتشاف أدوات MCP: {e}") from e

    await append_audit_log(
        session=session,
        actor=actor,
        event="mcp_tools_discovered",
        ref_id=server_id,
        details={"count": len(tools)},
    )
    await session.commit()
    return {"ok": True, "server_id": server_id, "count": len(tools), "tools": tools}


@router.get("/tools")
async def list_all_mcp_tools(
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    servers = await load_mcp_servers(session)
    flat: list[dict[str, Any]] = []
    for srv in servers:
        if not srv.get("enabled", True):
            continue
        for t in srv.get("discovered_tools", []):
            flat.append(
                {
                    "server_id": srv.get("id"),
                    "server_name": srv.get("name"),
                    **t,
                }
            )
    return {"count": len(flat), "tools": flat}
