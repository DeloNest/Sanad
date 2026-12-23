"""Conversation session helpers shared by the agent loop and the API."""

import re
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Conversation

AUTO_CONVERSATION_ID = "conv_auto"
_ATTACH_RE = re.compile(r"\[مستند مرفق:[^\]]*\]")
_UNTRUSTED_RE = re.compile(r"<untrusted[^>]*>.*?</untrusted[^>]*>", re.DOTALL)


def derive_title(message: str, limit: int = 48) -> str:
    """Short readable title from the first user message (no LLM call, zero latency)."""
    text = message
    if "طلب المستخدم:" in text:
        text = text.split("طلب المستخدم:", 1)[1]
    text = _UNTRUSTED_RE.sub(" ", text)
    text = _ATTACH_RE.sub(" ", text)
    text = " ".join(text.split()).strip(" .،:-")
    if not text:
        return "مستند مرفق"
    if len(text) > limit:
        cut = text[:limit].rsplit(" ", 1)[0] or text[:limit]
        text = cut + "…"
    return text


def _now() -> str:
    return datetime.now(UTC).isoformat()


async def ensure_conversation(
    session: AsyncSession,
    conversation_id: str | None,
    first_message: str,
    system_initiated: bool = False,
) -> str:
    """Return an existing conversation id or create it (idempotent)."""
    if system_initiated and not conversation_id:
        conversation_id = AUTO_CONVERSATION_ID
    conv_id = conversation_id or f"conv_{uuid.uuid4().hex[:16]}"
    existing = await session.get(Conversation, conv_id)
    now = _now()
    if existing is None:
        title = (
            "الإشعارات والمهام التلقائية"
            if conv_id == AUTO_CONVERSATION_ID
            else derive_title(first_message)
        )
        session.add(
            Conversation(
                id=conv_id,
                title=title,
                category="تلقائي" if conv_id == AUTO_CONVERSATION_ID else None,
                pinned=0,
                archived=0,
                title_auto=1,
                created_at=now,
                updated_at=now,
            )
        )
    else:
        existing.updated_at = now
        if existing.archived:
            existing.archived = 0
    await session.flush()
    return conv_id


async def touch_conversation(session: AsyncSession, conv_id: str) -> None:
    conv = await session.get(Conversation, conv_id)
    if conv is not None:
        conv.updated_at = _now()


async def get_conversation(session: AsyncSession, conv_id: str) -> Conversation | None:
    res = await session.execute(select(Conversation).where(Conversation.id == conv_id))
    return res.scalar_one_or_none()
