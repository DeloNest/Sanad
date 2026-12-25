"""Conversation sessions API: list, search, create, rename, categorize, pin, archive, delete."""

import json
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.security import require_web_auth
from app.core.audit import append_audit_log
from app.db.base import get_db_session
from app.db.models import ChatMessage, Conversation

router = APIRouter(prefix="/v1/conversations", tags=["conversations"])


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=120)
    category: str | None = Field(default=None, max_length=40)


class ConversationUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    category: str | None = Field(default=None, max_length=40)
    clear_category: bool = False
    pinned: bool | None = None
    archived: bool | None = None


def _serialize(c: Conversation, count: int = 0, preview: str | None = None) -> dict[str, Any]:
    return {
        "id": c.id,
        "title": c.title,
        "category": c.category,
        "pinned": bool(c.pinned),
        "archived": bool(c.archived),
        "created_at": c.created_at,
        "updated_at": c.updated_at,
        "message_count": count,
        "preview": preview,
    }


async def _get_or_404(session: AsyncSession, conv_id: str) -> Conversation:
    conv = await session.get(Conversation, conv_id)
    if conv is None:
        raise HTTPException(status_code=404, detail="المحادثة غير موجودة")
    return conv


@router.get("")
async def list_conversations(
    q: str | None = Query(default=None, max_length=100),
    category: str | None = Query(default=None, max_length=40),
    archived: bool = False,
    limit: int = Query(default=100, ge=1, le=500),
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    counts = (
        select(ChatMessage.conversation_id.label("cid"), func.count(ChatMessage.id).label("n"))
        .group_by(ChatMessage.conversation_id)
        .subquery()
    )
    stmt = (
        select(Conversation, func.coalesce(counts.c.n, 0))
        .outerjoin(counts, counts.c.cid == Conversation.id)
        .where(Conversation.archived == (1 if archived else 0))
    )
    if category:
        stmt = stmt.where(Conversation.category == category)
    if q and q.strip():
        like = f"%{q.strip()}%"
        msg_match = select(ChatMessage.conversation_id).where(ChatMessage.content.like(like))
        stmt = stmt.where(or_(Conversation.title.like(like), Conversation.id.in_(msg_match)))
    stmt = stmt.order_by(Conversation.pinned.desc(), Conversation.updated_at.desc()).limit(limit)
    rows = (await session.execute(stmt)).all()
    return [_serialize(c, int(n)) for c, n in rows]


@router.get("/categories")
async def list_categories(
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    stmt = (
        select(Conversation.category, func.count(Conversation.id))
        .where(Conversation.category.is_not(None), Conversation.archived == 0)
        .group_by(Conversation.category)
        .order_by(func.count(Conversation.id).desc())
    )
    return [{"name": n, "count": int(c)} for n, c in (await session.execute(stmt)).all() if n]


@router.post("")
async def create_conversation(
    req: ConversationCreate,
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    now = datetime.now(UTC).isoformat()
    title = (req.title or "").strip()
    conv = Conversation(
        id=f"conv_{uuid.uuid4().hex[:16]}",
        title=title or "محادثة جديدة",
        category=(req.category or "").strip() or None,
        pinned=0,
        archived=0,
        title_auto=0 if title else 1,
        created_at=now,
        updated_at=now,
    )
    session.add(conv)
    await session.commit()
    return _serialize(conv)


@router.get("/{conv_id}")
async def get_conversation(
    conv_id: str,
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    conv = await _get_or_404(session, conv_id)
    n = await session.scalar(
        select(func.count(ChatMessage.id)).where(ChatMessage.conversation_id == conv_id)
    )
    return _serialize(conv, int(n or 0))


@router.get("/{conv_id}/messages")
async def get_messages(
    conv_id: str,
    limit: int = Query(default=200, ge=1, le=1000),
    before: str | None = None,
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    await _get_or_404(session, conv_id)
    stmt = select(ChatMessage).where(ChatMessage.conversation_id == conv_id)
    if before:
        stmt = stmt.where(ChatMessage.created_at < before)
    stmt = stmt.order_by(ChatMessage.created_at.desc()).limit(limit)
    rows = list(reversed((await session.execute(stmt)).scalars().all()))
    return [
        {
            "id": r.id,
            "role": r.role,
            "source": r.source,
            "content": r.content,
            "attachments": json.loads(r.attachments_json) if r.attachments_json else [],
            "created_at": r.created_at,
            "conversation_id": r.conversation_id,
        }
        for r in rows
    ]


@router.patch("/{conv_id}")
async def update_conversation(
    conv_id: str,
    req: ConversationUpdate,
    actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    conv = await _get_or_404(session, conv_id)
    if req.title is not None:
        conv.title = req.title.strip() or conv.title
        conv.title_auto = 0
    if req.clear_category:
        conv.category = None
    elif req.category is not None:
        conv.category = req.category.strip() or None
    if req.pinned is not None:
        conv.pinned = 1 if req.pinned else 0
    if req.archived is not None:
        conv.archived = 1 if req.archived else 0
    await session.commit()
    return _serialize(conv)


@router.delete("/{conv_id}")
async def delete_conversation(
    conv_id: str,
    actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    conv = await _get_or_404(session, conv_id)
    res = await session.execute(delete(ChatMessage).where(ChatMessage.conversation_id == conv_id))
    await session.delete(conv)
    await append_audit_log(
        session=session,
        actor=f"user:{actor}",
        event="conversation_deleted",
        ref_id=conv_id,
        details={"messages": int(getattr(res, "rowcount", 0) or 0)},
    )
    await session.commit()
    return {"status": "deleted", "id": conv_id}


class BulkDeleteRequest(BaseModel):
    ids: list[str] = Field(default_factory=list)
    delete_all: bool = False


@router.post("/bulk-delete")
async def bulk_delete_conversations(
    req: BulkDeleteRequest,
    actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """حذف محادثات محددة أو مسح جميع المحادثات دفعة واحدة."""
    if req.delete_all:
        res_m = await session.execute(delete(ChatMessage))
        res_c = await session.execute(delete(Conversation))
        deleted_count = int(getattr(res_c, "rowcount", 0) or 0)
    else:
        clean_ids = [i.strip() for i in req.ids if i and i.strip()]
        if not clean_ids:
            return {"status": "ok", "deleted": 0}
        res_m = await session.execute(
            delete(ChatMessage).where(ChatMessage.conversation_id.in_(clean_ids))
        )
        res_c = await session.execute(delete(Conversation).where(Conversation.id.in_(clean_ids)))
        deleted_count = int(getattr(res_c, "rowcount", 0) or 0)

    await append_audit_log(
        session=session,
        actor=f"user:{actor}",
        event="conversations_bulk_deleted",
        details={
            "conversations": deleted_count,
            "messages": int(getattr(res_m, "rowcount", 0) or 0),
            "all": req.delete_all,
        },
    )
    await session.commit()
    return {"status": "deleted", "deleted": deleted_count}
