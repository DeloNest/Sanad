"""مخزن المعرفة الشخصية الهجين داخل SQLite (تقطيع ذكي + متجهات محلية/خارجية + دمج RRF)."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import uuid
from datetime import UTC, datetime
from typing import Any

import httpx
from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.llm.profiles import load_models_config
from app.core.text.normalize_ar import normalize_ar
from app.db.models import KnowledgeChunk

_TOKEN_SPLIT_RE = re.compile(r"[^\w\u0600-\u06FF]+")


def chunk_text(content: str, chunk_size: int = 900, overlap: int = 150) -> list[str]:
    """تقطيع النص إلى مقاطع دلالية متداخلة مع الحفاظ على حدود الفقرات والصفحات."""
    clean = (content or "").strip()
    if not clean:
        return []
    if len(clean) <= chunk_size:
        return [clean]

    paragraphs = [p.strip() for p in re.split(r"\n{2,}", clean) if p.strip()]
    chunks: list[str] = []
    current = ""

    for para in paragraphs:
        if len(para) > chunk_size:
            if current:
                chunks.append(current.strip())
                current = ""
            start = 0
            step = max(1, chunk_size - overlap)
            while start < len(para):
                piece = para[start : start + chunk_size].strip()
                if piece:
                    chunks.append(piece)
                start += step
            continue

        candidate = f"{current}\n\n{para}" if current else para
        if len(candidate) <= chunk_size:
            current = candidate
        else:
            if current:
                chunks.append(current.strip())
            tail = current[-overlap:].strip() if (overlap > 0 and len(current) > overlap) else ""
            current = f"{tail}\n\n{para}".strip() if tail else para

    if current.strip():
        chunks.append(current.strip())
    return chunks


def compute_local_embedding(raw_text: str, dims: int = 128) -> list[float]:
    """توليد متجه دلالي محلي حتمي وخفيف (بدون اعتماديات خارجية) يدعم العربية والإنجليزية."""
    norm = normalize_ar(raw_text).lower()
    if not norm:
        return [0.0] * dims

    vec = [0.0] * dims
    tokens = [t for t in _TOKEN_SPLIT_RE.split(norm) if len(t) >= 2]

    def _accumulate(feature: str, weight: float) -> None:
        digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % dims
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign * weight

    for tok in tokens[:400]:
        _accumulate(f"w:{tok}", 2.0)
        # char 3-grams لالتقاط الاشتقاقات الصرفية العربية وتصحيح الأخطاء الإملائية البسيطة
        if len(tok) >= 3:
            for i in range(min(len(tok) - 2, 10)):
                _accumulate(f"g:{tok[i : i + 3]}", 0.7)

    mag = math.sqrt(sum(v * v for v in vec))
    if mag <= 1e-9:
        return vec
    return [round(v / mag, 5) for v in vec]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na <= 1e-9 or nb <= 1e-9:
        return 0.0
    return dot / (na * nb)


async def compute_embedding(raw_text: str) -> list[float]:
    """استخدام مزود embeddings المهيّأ إن وُجد، مع التراجع التلقائي السريع للمتجه المحلي."""
    try:
        cfg = load_models_config()
        emb_prof = cfg.profiles.get("embeddings")
        if emb_prof and emb_prof.enabled and emb_prof.chain:
            entry = emb_prof.chain[0]
            api_key = entry.api_key or (
                os.environ.get(entry.api_key_env, "").strip() if entry.api_key_env else ""
            )
            headers: dict[str, str] = {"Content-Type": "application/json"}
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"
            async with httpx.AsyncClient(timeout=12.0) as client:
                resp = await client.post(
                    f"{entry.base_url.rstrip('/')}/embeddings",
                    headers=headers,
                    json={"model": entry.model, "input": raw_text[:4000]},
                )
                if resp.status_code == 200:
                    data = resp.json().get("data") or []
                    if data and isinstance(data[0].get("embedding"), list):
                        return [float(v) for v in data[0]["embedding"]]
    except Exception:  # noqa: BLE001
        pass
    return compute_local_embedding(raw_text)


async def index_document(
    session: AsyncSession,
    file_id: str | None,
    source_name: str,
    raw_text: str,
    workspace: str = "general",
) -> int:
    """تقطيع وفهرسة مستند أو ملاحظة داخل knowledge_chunks و knowledge_fts."""
    chunks = chunk_text(raw_text)
    if not chunks:
        return 0

    now_iso = datetime.now(UTC).isoformat()
    norm_source = normalize_ar(source_name)
    safe_workspace = (workspace or "general").strip().lower()[:64] or "general"

    # إذا أُعيدت فهرسة نفس file_id نحذف المقاطع القديمة أولاً لتجنب التكرار
    if file_id:
        await delete_document_chunks(session, file_id)

    count = 0
    for idx, ch in enumerate(chunks):
        chunk_id = f"chk_{uuid.uuid4().hex[:14]}"
        norm_content = normalize_ar(ch)
        emb = await compute_embedding(ch)
        row = KnowledgeChunk(
            id=chunk_id,
            file_id=file_id,
            source_name=source_name[:240],
            workspace=safe_workspace,
            chunk_index=idx,
            content=ch,
            content_norm=norm_content,
            embedding_json=json.dumps(emb),
            created_at=now_iso,
        )
        session.add(row)
        await session.flush()

        rowid_res = await session.execute(
            text("SELECT rowid FROM knowledge_chunks WHERE id = :id"),
            {"id": chunk_id},
        )
        rowid = rowid_res.scalar_one()
        await session.execute(
            text(
                """
                INSERT INTO knowledge_fts(rowid, content_norm, source_norm)
                VALUES (:rowid, :content_norm, :source_norm)
                """
            ),
            {"rowid": rowid, "content_norm": norm_content, "source_norm": norm_source},
        )
        count += 1

    await session.flush()
    return count


async def delete_document_chunks(session: AsyncSession, file_id: str) -> int:
    """حذف كافة مقاطع مستند من قاعدة المعرفة وفهرس FTS5 (توافق R-21)."""
    res = await session.execute(select(KnowledgeChunk.id).where(KnowledgeChunk.file_id == file_id))
    ids = list(res.scalars().all())
    if not ids:
        return 0
    await session.execute(delete(KnowledgeChunk).where(KnowledgeChunk.file_id == file_id))
    await session.flush()
    return len(ids)


async def list_indexed_documents(
    session: AsyncSession,
    workspace: str | None = None,
) -> list[dict[str, Any]]:
    """استعراض المستندات المفهرسة مع عدد المقاطع ومساحة العمل."""
    stmt = select(
        KnowledgeChunk.file_id,
        KnowledgeChunk.source_name,
        KnowledgeChunk.workspace,
        func.count(KnowledgeChunk.id).label("chunks_count"),
        func.max(KnowledgeChunk.created_at).label("updated_at"),
    ).group_by(KnowledgeChunk.file_id, KnowledgeChunk.source_name, KnowledgeChunk.workspace)
    if workspace:
        stmt = stmt.where(KnowledgeChunk.workspace == workspace.strip().lower())
    stmt = stmt.order_by(func.max(KnowledgeChunk.created_at).desc())

    rows = (await session.execute(stmt)).all()
    return [
        {
            "file_id": r.file_id or "",
            "source_name": r.source_name,
            "workspace": r.workspace,
            "chunks_count": int(r.chunks_count or 0),
            "updated_at": r.updated_at or "",
        }
        for r in rows
    ]


async def hybrid_search(
    session: AsyncSession,
    query: str,
    limit: int = 6,
    workspace: str | None = None,
) -> list[dict[str, Any]]:
    """بحث هجين يجمع FTS5 BM25 مع التشابه المتجهي عبر Reciprocal Rank Fusion (RRF)."""
    norm_q = normalize_ar(query)
    if not norm_q:
        return []

    ws_filter = workspace.strip().lower() if workspace else None
    rrf_k = 60.0
    scores: dict[str, float] = {}
    records: dict[str, dict[str, Any]] = {}

    # 1. بحث الكلمات المفتاحية عبر FTS5
    clean_tokens = [
        tok for tok in re.sub(r'["\'*():^+\-؟?.,!،؛]', " ", norm_q).split() if len(tok) >= 2
    ]
    if clean_tokens:
        fts_query = " OR ".join(f'"{tok}"*' for tok in clean_tokens[:12])
        ws_sql = "AND k.workspace = :ws" if ws_filter else ""
        sql = text(
            f"""
            SELECT k.id, k.file_id, k.source_name, k.workspace, k.chunk_index, k.content
            FROM knowledge_fts f
            JOIN knowledge_chunks k ON k.rowid = f.rowid
            WHERE knowledge_fts MATCH :q {ws_sql}
            LIMIT 20
            """
        )
        params: dict[str, Any] = {"q": fts_query}
        if ws_filter:
            params["ws"] = ws_filter
        fts_rows = (await session.execute(sql, params)).all()
        for rank, r in enumerate(fts_rows, start=1):
            scores[r.id] = scores.get(r.id, 0.0) + 1.0 / (rrf_k + rank)
            records[r.id] = {
                "id": r.id,
                "file_id": r.file_id,
                "source_name": r.source_name,
                "workspace": r.workspace,
                "chunk_index": r.chunk_index,
                "content": r.content,
            }

    # 2. البحث الدلالي بالتشابه المتجهي (Cosine Similarity)
    query_vec = await compute_embedding(query)
    cand_stmt = select(KnowledgeChunk).order_by(KnowledgeChunk.created_at.desc()).limit(250)
    if ws_filter:
        cand_stmt = cand_stmt.where(KnowledgeChunk.workspace == ws_filter)
    candidates = (await session.execute(cand_stmt)).scalars().all()

    scored_vec: list[tuple[float, KnowledgeChunk]] = []
    for chunk in candidates:
        try:
            vec = json.loads(chunk.embedding_json)
            if not isinstance(vec, list):
                continue
            sim = cosine_similarity(query_vec, vec)
            if sim > 0.08:
                scored_vec.append((sim, chunk))
        except Exception:  # noqa: BLE001
            continue

    scored_vec.sort(key=lambda pair: pair[0], reverse=True)
    for rank, (_, chunk) in enumerate(scored_vec[:20], start=1):
        scores[chunk.id] = scores.get(chunk.id, 0.0) + 1.0 / (rrf_k + rank)
        if chunk.id not in records:
            records[chunk.id] = {
                "id": chunk.id,
                "file_id": chunk.file_id,
                "source_name": chunk.source_name,
                "workspace": chunk.workspace,
                "chunk_index": chunk.chunk_index,
                "content": chunk.content,
            }

    ranked_ids = sorted(scores.keys(), key=lambda cid: scores[cid], reverse=True)[:limit]
    return [{**records[cid], "score": round(scores[cid], 5)} for cid in ranked_ids]
