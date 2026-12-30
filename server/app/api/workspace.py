"""نقاط نهاية مساحة عمل سند الموحدة (المحادثة، الموافقات، المهام، الذاكرة، الملفات، التكلفة، المهارات)."""

import json
import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.security import require_web_auth
from app.core.agent.memory import forget_memory, remember
from app.core.audit import append_audit_log
from app.core.hitl.engine import hitl_engine
from app.core.queue.manager import task_queue
from app.core.scheduler.nl_parser import parse_natural_schedule
from app.core.text.normalize_ar import normalize_ar
from app.db.base import get_db_session
from app.db.models import Action, AgentTask, ChatMessage, File, Job, LLMUsage, Memory, SkillProposal

router = APIRouter(prefix="/v1/workspace", tags=["workspace"])


class ApprovalDecisionRequest(BaseModel):
    version: int
    args_hash: str
    decision: Literal["APPROVE", "REJECT"]
    edited_text: str | None = None
    biometric_ok: bool = False


class MemoryCreateRequest(BaseModel):
    category: Literal["preference", "fact", "project", "style", "person"] = "fact"
    content: str = Field(..., min_length=2, max_length=2000)


class MemoryUpdateRequest(BaseModel):
    category: Literal["preference", "fact", "project", "style", "person"] | None = None
    content: str = Field(..., min_length=2, max_length=2000)


class ScheduleNLRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    schedule_text: str = Field(..., min_length=2, max_length=200)
    notes: str | None = None
    kind: Literal["reminder", "routine"] = "reminder"
    prompt: str | None = Field(default=None, max_length=2000)


class SkillProposeRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    description: str = Field(..., min_length=4, max_length=500)
    steps: list[dict[str, Any]]
    source: str = "task_success"


class SkillDecisionRequest(BaseModel):
    decision: Literal["APPROVE", "REJECT"]


@router.get("/chat/history")
async def get_chat_history(
    limit: int = 50,
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    res = await session.execute(
        select(ChatMessage).order_by(ChatMessage.created_at.desc()).limit(min(limit, 200))
    )
    rows = list(reversed(res.scalars().all()))
    return [
        {
            "id": r.id,
            "role": r.role,
            "source": r.source,
            "content": r.content,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.get("/approvals")
async def list_approvals(
    status_filter: str | None = None,
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    stmt = select(Action).order_by(Action.created_at.desc()).limit(50)
    if status_filter:
        stmt = stmt.where(Action.status == status_filter)
    res = await session.execute(stmt)
    rows = res.scalars().all()
    return [
        {
            "id": a.id,
            "version": a.version,
            "kind": a.kind,
            "executor": a.executor,
            "risk_tier": a.risk_tier,
            "args_hash": a.args_hash,
            "status": a.status,
            "preview": json.loads(a.preview_json) if a.preview_json else {},
            "warnings": json.loads(a.warnings_json) if a.warnings_json else [],
            "created_at": a.created_at,
            "expires_at": a.expires_at,
            "decided_at": a.decided_at,
            "result": json.loads(a.result_json) if a.result_json else None,
        }
        for a in rows
    ]


@router.post("/approvals/{action_id}/decide")
async def decide_approval(
    action_id: str,
    req: ApprovalDecisionRequest,
    actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    try:
        updated = await hitl_engine.process_decision(
            session=session,
            device_id=actor,
            action_id=action_id,
            version=req.version,
            args_hash=req.args_hash,
            decision=req.decision,
            edited_text=req.edited_text,
            biometric_ok=req.biometric_ok,
        )
        return {
            "id": updated.id,
            "version": updated.version,
            "status": updated.status,
            "args_hash": updated.args_hash,
            "result": json.loads(updated.result_json) if updated.result_json else None,
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.get("/tasks")
async def list_tasks_and_jobs(
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    t_res = await session.execute(select(AgentTask).order_by(AgentTask.created_at.desc()).limit(40))
    j_res = await session.execute(select(Job).order_by(Job.run_at.desc()).limit(40))
    return {
        "agent_tasks": [
            {
                "id": t.id,
                "kind": t.kind,
                "status": t.status,
                "attempt_count": t.attempt_count,
                "error": t.error,
                "created_at": t.created_at,
                "started_at": t.started_at,
                "completed_at": t.completed_at,
            }
            for t in t_res.scalars().all()
        ],
        "scheduled_jobs": [
            {
                "id": j.id,
                "kind": j.kind,
                "run_at": j.run_at,
                "status": j.status,
                "payload": json.loads(j.payload_json) if j.payload_json else {},
                "created_at": j.created_at,
            }
            for j in j_res.scalars().all()
        ],
    }


@router.post("/tasks/{task_id}/cancel")
async def cancel_task_endpoint(
    task_id: str,
    _actor: str = Depends(require_web_auth),
) -> dict[str, Any]:
    ok = await task_queue.cancel(task_id)
    if not ok:
        raise HTTPException(status_code=404, detail="المهمة غير موجودة أو انتهت بالفعل")
    return {"ok": True, "task_id": task_id, "status": "CANCELLED"}


@router.post("/jobs/schedule", status_code=status.HTTP_201_CREATED)
async def schedule_natural_job(
    req: ScheduleNLRequest,
    actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    parsed = parse_natural_schedule(req.schedule_text)
    now_iso = datetime.now(UTC).isoformat()
    prefix = "rtn" if req.kind == "routine" else "job"
    job_id = f"{prefix}_{uuid.uuid4().hex[:14]}"
    payload: dict[str, Any] = {
        "title": req.title,
        "notes": req.notes,
        "device_id": actor,
        "recurrence": parsed.recurrence,
        "summary_ar": parsed.summary_ar,
    }
    if req.kind == "routine":
        payload["prompt"] = (req.prompt or req.notes or req.title).strip()
    session.add(
        Job(
            id=job_id,
            kind=req.kind,
            run_at=parsed.run_at_iso,
            payload_json=json.dumps(payload, ensure_ascii=False),
            status="scheduled",
            created_at=now_iso,
        )
    )
    await session.commit()
    return {
        "id": job_id,
        "kind": req.kind,
        "title": req.title,
        "run_at": parsed.run_at_iso,
        "recurrence": parsed.recurrence,
        "summary_ar": parsed.summary_ar,
    }


@router.post("/jobs/{job_id}/run-now")
async def run_job_now(
    job_id: str,
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """تشغيل روتين مجدول فوراً وإرجاع نتيجته."""
    from app.workers.jobs_dispatcher import execute_routine_job

    job = await session.scalar(select(Job).where(Job.id == job_id))
    if not job:
        raise HTTPException(status_code=404, detail="المهمة أو الروتين غير موجود")
    if job.kind != "routine":
        raise HTTPException(status_code=400, detail="التشغيل الفوري متاح لمهام الروتين الذكي فقط")
    result = await execute_routine_job(session, job)
    await session.commit()
    return {"ok": True, **result}


@router.delete("/jobs/{job_id}")
async def delete_job_endpoint(
    job_id: str,
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    job = await session.scalar(select(Job).where(Job.id == job_id))
    if not job:
        raise HTTPException(status_code=404, detail="المهمة غير موجودة")
    await session.delete(job)
    await session.commit()
    return {"ok": True, "id": job_id}


@router.get("/memories")
async def list_memories(
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    res = await session.execute(select(Memory).order_by(Memory.created_at.desc()).limit(200))
    return [
        {
            "id": m.id,
            "category": m.category,
            "content": m.content,
            "source": m.source,
            "created_at": m.created_at,
        }
        for m in res.scalars().all()
    ]


@router.post("/memories", status_code=status.HTTP_201_CREATED)
async def create_memory_endpoint(
    req: MemoryCreateRequest,
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    mem = await remember(category=req.category, content=req.content, source="user", session=session)
    await session.commit()
    return {
        "id": mem.id,
        "category": mem.category,
        "content": mem.content,
        "source": mem.source,
        "created_at": mem.created_at,
    }


@router.put("/memories/{memory_id}")
async def update_memory_endpoint(
    memory_id: str,
    req: MemoryUpdateRequest,
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    res = await session.execute(select(Memory).where(Memory.id == memory_id))
    mem = res.scalar_one_or_none()
    if not mem:
        raise HTTPException(status_code=404, detail="الذاكرة غير موجودة")

    norm = normalize_ar(req.content)
    mem.content = req.content
    mem.content_norm = norm
    if req.category:
        mem.category = req.category
    await session.flush()

    rowid_res = await session.execute(
        text("SELECT rowid FROM memories WHERE id = :id"), {"id": memory_id}
    )
    rowid = rowid_res.scalar_one_or_none()
    if rowid is not None:
        await session.execute(text("DELETE FROM memories_fts WHERE rowid = :r"), {"r": rowid})
        await session.execute(
            text("INSERT INTO memories_fts(rowid, content_norm) VALUES (:r, :c)"),
            {"r": rowid, "c": norm},
        )
    await session.commit()
    return {"id": mem.id, "category": mem.category, "content": mem.content}


@router.delete("/memories/{memory_id}")
async def delete_memory_endpoint(
    memory_id: str,
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, bool]:
    deleted = await forget_memory(memory_id, session=session)
    if not deleted:
        raise HTTPException(status_code=404, detail="الذاكرة غير موجودة")
    await session.commit()
    return {"ok": True}


@router.get("/files")
async def list_files(
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    res = await session.execute(select(File).order_by(File.created_at.desc()).limit(100))
    return [
        {
            "id": f.id,
            "filename": f.path.replace("\\", "/").split("/")[-1],
            "mime": f.mime,
            "size_bytes": f.size_bytes,
            "created_at": f.created_at,
            "expires_at": f.expires_at,
            "download_url": f"/v1/files/{f.id}/download",
        }
        for f in res.scalars().all()
    ]


@router.get("/usage")
async def get_usage_summary(
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    today_prefix = datetime.now(UTC).strftime("%Y-%m-%d")
    stmt_today = select(
        func.coalesce(func.sum(LLMUsage.tokens_in), 0),
        func.coalesce(func.sum(LLMUsage.tokens_out), 0),
        func.coalesce(func.sum(LLMUsage.cost_est), 0.0),
        func.count(LLMUsage.id),
    ).where(LLMUsage.ts.startswith(today_prefix))
    t_in, t_out, t_cost, t_calls = (await session.execute(stmt_today)).one()

    recent_res = await session.execute(select(LLMUsage).order_by(LLMUsage.id.desc()).limit(20))
    return {
        "today": {
            "tokens_in": int(t_in or 0),
            "tokens_out": int(t_out or 0),
            "cost_usd": round(float(t_cost or 0.0), 6),
            "calls": int(t_calls or 0),
        },
        "recent": [
            {
                "id": u.id,
                "ts": u.ts,
                "profile": u.profile,
                "model": u.model,
                "tokens_in": u.tokens_in or 0,
                "tokens_out": u.tokens_out or 0,
                "cost_est": round(float(u.cost_est or 0.0), 6),
                "latency_ms": u.latency_ms or 0,
                "ok": bool(u.ok),
            }
            for u in recent_res.scalars().all()
        ],
    }


@router.get("/skills")
async def list_skills(
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    res = await session.execute(
        select(SkillProposal).order_by(SkillProposal.created_at.desc()).limit(100)
    )
    return [
        {
            "id": s.id,
            "name": s.name,
            "description": s.description,
            "steps": json.loads(s.steps_json) if s.steps_json else [],
            "source": s.source,
            "status": s.status,
            "created_at": s.created_at,
            "approved_at": s.approved_at,
        }
        for s in res.scalars().all()
    ]


@router.post("/skills/propose", status_code=status.HTTP_201_CREATED)
async def propose_skill(
    req: SkillProposeRequest,
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """اقتراح مهارة جديدة — تبقى PENDING_APPROVAL ولا تُفعّل إلا بموافقة المستخدم الصريحة."""
    sid = f"skl_{uuid.uuid4().hex[:14]}"
    now_iso = datetime.now(UTC).isoformat()
    row = SkillProposal(
        id=sid,
        name=req.name,
        description=req.description,
        steps_json=json.dumps(req.steps, ensure_ascii=False),
        source=req.source,
        status="PENDING_APPROVAL",
        created_at=now_iso,
    )
    session.add(row)
    await session.commit()
    return {"id": sid, "status": row.status, "name": row.name}


@router.post("/skills/{skill_id}/decide")
async def decide_skill(
    skill_id: str,
    req: SkillDecisionRequest,
    actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    res = await session.execute(select(SkillProposal).where(SkillProposal.id == skill_id))
    skill = res.scalar_one_or_none()
    if not skill:
        raise HTTPException(status_code=404, detail="المهارة غير موجودة")
    now_iso = datetime.now(UTC).isoformat()
    skill.status = "APPROVED" if req.decision == "APPROVE" else "REJECTED"
    if req.decision == "APPROVE":
        skill.approved_at = now_iso
    await append_audit_log(
        session=session,
        actor=actor,
        event=f"skill_{skill.status.lower()}",
        ref_id=skill.id,
        details={"name": skill.name},
    )
    await session.commit()
    return {"id": skill.id, "status": skill.status}


class SearchConfigRequest(BaseModel):
    searxng_url: str = Field(default="", max_length=300)
    tavily_api_key: str | None = None
    brave_api_key: str | None = None


@router.get("/search-config")
async def get_search_config(
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    from app.core.safety.sandbox import SecretVault
    from app.db.models import Setting

    row = await session.scalar(select(Setting).where(Setting.key == "search_config"))
    cfg = json.loads(row.value_json) if (row and row.value_json) else {}
    return {
        "searxng_url": str(cfg.get("searxng_url") or ""),
        "has_tavily_key": bool(await SecretVault.get_secret(session, "search.tavily_api_key")),
        "has_brave_key": bool(await SecretVault.get_secret(session, "search.brave_api_key")),
    }


@router.post("/search-config")
async def update_search_config(
    req: SearchConfigRequest,
    actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    from app.core.safety.sandbox import SecretVault, validate_outbound_url_async
    from app.db.models import Setting

    clean_url = req.searxng_url.strip()
    if clean_url:
        ok, reason = await validate_outbound_url_async(clean_url, allow_local_llm=True)
        if not ok:
            raise HTTPException(status_code=403, detail=reason)

    now_iso = datetime.now(UTC).isoformat()
    raw = json.dumps({"searxng_url": clean_url}, ensure_ascii=False)
    row = await session.scalar(select(Setting).where(Setting.key == "search_config"))
    if row:
        row.value_json = raw
        row.updated_at = now_iso
    else:
        session.add(Setting(key="search_config", value_json=raw, updated_at=now_iso))

    if req.tavily_api_key and req.tavily_api_key.strip():
        await SecretVault.set_secret(session, "search.tavily_api_key", req.tavily_api_key.strip())
    if req.brave_api_key and req.brave_api_key.strip():
        await SecretVault.set_secret(session, "search.brave_api_key", req.brave_api_key.strip())

    await append_audit_log(session=session, actor=actor, event="search_config_updated")
    await session.commit()
    return {"ok": True, "searxng_url": clean_url}


SOUL_MD_KEY = "sanad_soul_md"


class SoulMdRequest(BaseModel):
    content: str = Field(default="", max_length=12000)


@router.get("/soul")
async def get_soul_md(
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    from app.db.models import Setting

    row = await session.scalar(select(Setting).where(Setting.key == SOUL_MD_KEY))
    if not row or not row.value_json:
        return {"content": "", "updated_at": None, "length": 0}
    try:
        data = json.loads(row.value_json)
        content = str(data.get("content") or "") if isinstance(data, dict) else str(row.value_json)
    except Exception:  # noqa: BLE001
        content = ""
    return {"content": content, "updated_at": row.updated_at, "length": len(content)}


@router.put("/soul")
async def save_soul_md(
    req: SoulMdRequest,
    actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    from app.db.models import Setting

    cleaned = req.content.strip()
    now_iso = datetime.now(UTC).isoformat()
    raw = json.dumps({"content": cleaned}, ensure_ascii=False)
    row = await session.scalar(select(Setting).where(Setting.key == SOUL_MD_KEY))
    if row:
        row.value_json = raw
        row.updated_at = now_iso
    else:
        session.add(Setting(key=SOUL_MD_KEY, value_json=raw, updated_at=now_iso))
    await append_audit_log(
        session=session,
        actor=actor,
        event="soul_md_updated",
        details={"length": len(cleaned)},
    )
    await session.commit()
    return {"ok": True, "content": cleaned, "length": len(cleaned)}


@router.delete("/soul")
async def clear_soul_md(
    actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    from app.db.models import Setting

    row = await session.scalar(select(Setting).where(Setting.key == SOUL_MD_KEY))
    if row:
        await session.delete(row)
        await append_audit_log(session=session, actor=actor, event="soul_md_cleared")
        await session.commit()
    return {"ok": True}
