"""نقاط نهاية مكتبة المعرفة الشخصية والبحث الهجين (RAG API)."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.security import require_web_auth
from app.core.rag.store import (
    delete_document_chunks,
    hybrid_search,
    index_document,
    list_indexed_documents,
)
from app.db.base import get_db_session

router = APIRouter(prefix="/v1/knowledge", tags=["knowledge"])


class KnowledgeSearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=400)
    workspace: str | None = None
    limit: int = Field(default=6, ge=1, le=20)


class KnowledgeNoteRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=160)
    content: str = Field(..., min_length=4, max_length=40000)
    workspace: str = Field(default="general", max_length=64)


@router.get("/documents")
async def get_knowledge_documents(
    workspace: str | None = None,
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    return await list_indexed_documents(session, workspace=workspace)


@router.post("/search")
async def search_knowledge_endpoint(
    req: KnowledgeSearchRequest,
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    results = await hybrid_search(
        session,
        query=req.query,
        limit=req.limit,
        workspace=req.workspace,
    )
    return {"query": req.query, "count": len(results), "results": results}


@router.post("/notes", status_code=status.HTTP_201_CREATED)
async def add_knowledge_note(
    req: KnowledgeNoteRequest,
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    note_id = f"note_{uuid.uuid4().hex[:12]}"
    count = await index_document(
        session=session,
        file_id=note_id,
        source_name=req.title.strip(),
        raw_text=req.content.strip(),
        workspace=req.workspace,
    )
    await session.commit()
    return {
        "ok": True,
        "file_id": note_id,
        "title": req.title.strip(),
        "workspace": req.workspace,
        "indexed_chunks": count,
    }


@router.delete("/documents/{file_id}")
async def remove_knowledge_document(
    file_id: str,
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    removed = await delete_document_chunks(session, file_id)
    if not removed:
        raise HTTPException(status_code=404, detail="المستند غير موجود في قاعدة المعرفة.")
    await session.commit()
    return {"ok": True, "file_id": file_id, "deleted_chunks": removed}
