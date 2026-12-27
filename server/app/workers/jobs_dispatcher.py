"""معالج المهام والتذكيرات والروتين التلقائي المستحق (Scheduled Jobs & Routines Dispatcher)."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.safety.logging_filter import logger
from app.core.ws.connection_manager import connection_manager
from app.db.base import async_session_factory
from app.db.models import Action, Device, Job, OutboundMessage


def compute_next_run_at(current_run_at_iso: str, recurrence: str | None) -> str | None:
    """حساب موعد التشغيل القادم للمهام والروتين المتكرر (hourly / daily / weekly:<wd> / weekdays)."""
    if not recurrence:
        return None
    rec = recurrence.strip().lower()
    try:
        base = datetime.fromisoformat(current_run_at_iso)
    except ValueError:
        base = datetime.now(UTC)
    if base.tzinfo is None:
        base = base.replace(tzinfo=UTC)

    now = datetime.now(UTC)
    if rec == "hourly":
        nxt = base + timedelta(hours=1)
        while nxt <= now:
            nxt += timedelta(hours=1)
        return nxt.isoformat()

    if rec == "daily":
        nxt = base + timedelta(days=1)
        while nxt <= now:
            nxt += timedelta(days=1)
        return nxt.isoformat()

    if rec == "weekdays":
        nxt = base + timedelta(days=1)
        while nxt <= now or nxt.weekday() in (4, 5):  # جمعة وسبت في السعودية
            nxt += timedelta(days=1)
        return nxt.isoformat()

    if rec.startswith("weekly"):
        nxt = base + timedelta(days=7)
        while nxt <= now:
            nxt += timedelta(days=7)
        return nxt.isoformat()

    return None


async def execute_routine_job(session: AsyncSession, job: Job) -> dict[str, Any]:
    """تنفيذ روتين تلقائي ذكي عبر حلقة الوكيل وتسليم نتيجته في محادثة مخصصة وإشعار."""
    from app.core.agent.loop import agent_runner

    now_iso = datetime.now(UTC).isoformat()
    payload = json.loads(job.payload_json) if job.payload_json else {}
    title = str(payload.get("title") or "روتين تلقائي")
    prompt = str(payload.get("prompt") or payload.get("notes") or title).strip()
    device_id = str(payload.get("device_id") or "web_owner")
    conv_id = str(payload.get("conversation_id") or f"conv_rtn_{job.id[-10:]}")

    reply = await agent_runner.run(
        device_id=device_id,
        user_message=f"[تنفيذ روتين تلقائي: {title}]\n{prompt}",
        session=session,
        conversation_id=conv_id,
    )

    payload["conversation_id"] = conv_id
    payload["last_run_at"] = now_iso
    payload["last_result_preview"] = reply[:400]
    job.payload_json = json.dumps(payload, ensure_ascii=False)

    # إرسال إشعار بنتيجة الروتين للجهاز المقترن إن وُجد
    target_device = device_id
    if target_device == "web_owner":
        dev_id = await session.scalar(
            select(Device.id)
            .where(Device.revoked_at.is_(None))
            .order_by(Device.last_seen_at.desc())
            .limit(1)
        )
        if dev_id:
            target_device = dev_id

    if target_device and target_device != "web_owner":
        session.add(
            OutboundMessage(
                device_id=target_device,
                type="reminder_alert",
                payload_json=json.dumps(
                    {
                        "title": f"روتين: {title}",
                        "notes": reply[:300],
                        "job_id": job.id,
                        "due_time": now_iso,
                    },
                    ensure_ascii=False,
                ),
                created_at=now_iso,
            )
        )

    return {
        "job_id": job.id,
        "title": title,
        "conversation_id": conv_id,
        "reply": reply,
        "ran_at": now_iso,
    }


async def process_due_jobs() -> int:
    """فحص وتنفيذ المهام والتذكيرات والروتين التلقائي مع إعادة جدولة المتكرر تلقائياً."""
    now_iso = datetime.now(UTC).isoformat()
    processed_count = 0

    async with async_session_factory() as session:
        stmt = (
            select(Job)
            .where(Job.run_at <= now_iso)
            .where(Job.status.in_(["scheduled", "approved"]))
        )
        res = await session.execute(stmt)
        due_jobs = res.scalars().all()

        for job in due_jobs:
            try:
                payload = json.loads(job.payload_json) if job.payload_json else {}
                recurrence = payload.get("recurrence")

                if job.kind == "routine":
                    logger.info("routine_due_executing", job_id=job.id, title=payload.get("title"))
                    await execute_routine_job(session, job)
                    next_run = compute_next_run_at(job.run_at, recurrence)
                    if next_run:
                        job.run_at = next_run
                        job.status = "scheduled"
                    else:
                        job.status = "completed"
                    processed_count += 1

                elif job.kind == "reminder":
                    title = payload.get("title", "تذكير")
                    device_id = payload.get("device_id")
                    logger.info("reminder_due", job_id=job.id, title=title)

                    if device_id and device_id != "web_owner":
                        outbound = OutboundMessage(
                            device_id=device_id,
                            type="reminder_alert",
                            payload_json=json.dumps(
                                {
                                    "title": title,
                                    "notes": payload.get("notes"),
                                    "job_id": job.id,
                                    "due_time": job.run_at,
                                },
                                ensure_ascii=False,
                            ),
                            created_at=now_iso,
                        )
                        session.add(outbound)

                    next_run = compute_next_run_at(job.run_at, recurrence)
                    if next_run:
                        job.run_at = next_run
                        job.status = "scheduled"
                    else:
                        job.status = "completed"
                    processed_count += 1

                elif job.kind == "scheduled_message":
                    if job.action_id:
                        stmt_act = select(Action).where(Action.id == job.action_id)
                        res_act = await session.execute(stmt_act)
                        action = res_act.scalar_one_or_none()

                        if action and action.status == "APPROVED":
                            logger.info(
                                "scheduled_message_dispatching", job_id=job.id, action_id=action.id
                            )
                            action_args = json.loads(action.args_json) if action.args_json else {}
                            exec_payload = {
                                "action_id": action.id,
                                "version": action.version,
                                "kind": "send_reply",
                                "args": {
                                    "app_package": action_args.get("app_package")
                                    or payload.get("app_package"),
                                    "thread_key": action_args.get("thread_key")
                                    or payload.get("thread_key"),
                                    "text": action_args.get("draft_text")
                                    or action_args.get("text")
                                    or payload.get("draft_text"),
                                },
                            }
                            target_device_id = (
                                action.decided_by_device
                                if action.decided_by_device
                                and action.decided_by_device != "web_owner"
                                else str(payload.get("device_id") or "")
                            )
                            if not target_device_id or target_device_id == "web_owner":
                                stmt_dev = (
                                    select(Device.id)
                                    .where(Device.revoked_at.is_(None))
                                    .order_by(Device.last_seen_at.desc())
                                    .limit(1)
                                )
                                res_dev = await session.execute(stmt_dev)
                                target_device_id = res_dev.scalar_one_or_none() or ""

                            if not target_device_id:
                                continue

                            outbound = OutboundMessage(
                                device_id=target_device_id,
                                type="exec_command",
                                payload_json=json.dumps(exec_payload, ensure_ascii=False),
                                created_at=now_iso,
                            )
                            session.add(outbound)
                            action.status = "EXECUTING"
                            job.status = "completed"
                            processed_count += 1
                        elif action and action.status in ["REJECTED", "EXPIRED", "CANCELLED"]:
                            job.status = "cancelled"
                            processed_count += 1

                elif job.kind == "todo":
                    job.status = "completed"
                    processed_count += 1

            except Exception as e:
                logger.error("due_job_processing_failed", job_id=job.id, error=str(e))
                # منع حلقة فشل لا نهائية في الروتين الفاشل؛ تسجيل الخطأ بوضوح
                if job.kind == "routine":
                    with_err = json.loads(job.payload_json) if job.payload_json else {}
                    with_err["last_error"] = str(e)[:300]
                    job.payload_json = json.dumps(with_err, ensure_ascii=False)
                    next_run = compute_next_run_at(job.run_at, with_err.get("recurrence"))
                    if next_run:
                        job.run_at = next_run
                    else:
                        job.status = "failed"
                    processed_count += 1

        if processed_count > 0:
            await session.commit()
            await connection_manager.broadcast_json(
                {
                    "type": "due_jobs_processed",
                    "count": processed_count,
                    "event_id": uuid.uuid4().hex[:8],
                }
            )

    return processed_count
