"""زر الإيقاف الطارئ الحقيقي (Emergency Kill Switch - R-17).

يوقف الوكيل فوراً، يلغي المهام الجارية في الطابور، يلغي الموافقات المعلقة، ويوثق في سجل التدقيق.
"""

import json
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import append_audit_log
from app.core.queue.manager import task_queue
from app.core.ws.connection_manager import connection_manager
from app.core.ws.protocol import make_envelope
from app.db.models import Action, AgentTask, Setting

KILL_SWITCH_KEY = "agent_emergency_killed"


async def is_kill_switch_active(session: AsyncSession) -> bool:
    """التحقق من تفعيل زر الإيقاف الطارئ (R-17)."""
    res = await session.execute(select(Setting).where(Setting.key == KILL_SWITCH_KEY))
    setting = res.scalar_one_or_none()
    if not setting:
        return False
    try:
        val = json.loads(setting.value_json)
        if isinstance(val, dict):
            return bool(val.get("killed", False))
        return bool(val)
    except Exception:
        return False


async def set_kill_switch(
    session: AsyncSession,
    active: bool,
    actor: str = "user",
    reason: str = "",
) -> dict[str, object]:
    """تفعيل أو تعطيل زر الإيقاف الطارئ وتنفيذ الإيقاف الفوري للمهام عند التفعيل."""
    now_iso = datetime.now(UTC).isoformat()
    payload = {"killed": active, "actor": actor, "reason": reason, "ts": now_iso}

    res = await session.execute(select(Setting).where(Setting.key == KILL_SWITCH_KEY))
    setting = res.scalar_one_or_none()
    if setting:
        setting.value_json = json.dumps(payload, ensure_ascii=False)
        setting.updated_at = now_iso
    else:
        session.add(
            Setting(
                key=KILL_SWITCH_KEY,
                value_json=json.dumps(payload, ensure_ascii=False),
                updated_at=now_iso,
            )
        )

    cancelled_actions = 0
    cancelled_tasks = 0

    if active:
        # 1. إلغاء جميع الموافقات المعلقة فوراً
        act_res = await session.execute(
            update(Action)
            .where(Action.status == "PENDING_APPROVAL")
            .values(status="CANCELLED", decided_at=now_iso, decided_by_device=actor)
        )
        cancelled_actions = int(getattr(act_res, "rowcount", 0) or 0)

        # 2. إلغاء جميع المهام الجارية والمعلقة في الطابور
        tsk_res = await session.execute(
            select(AgentTask.id).where(AgentTask.status.in_(("QUEUED", "RUNNING")))
        )
        active_task_ids = list(tsk_res.scalars().all())
        await session.commit()
        for tid in active_task_ids:
            if await task_queue.cancel(tid):
                cancelled_tasks += 1

    await append_audit_log(
        session=session,
        actor=actor,
        event="emergency_kill_switch_activated" if active else "emergency_kill_switch_deactivated",
        details={
            "reason": reason,
            "cancelled_actions": cancelled_actions,
            "cancelled_tasks": cancelled_tasks,
        },
    )
    await session.commit()

    await connection_manager.broadcast_json(
        make_envelope(
            "kill_switch_update",
            {"active": active, "reason": reason, "ts": now_iso},
        )
    )
    return {
        "active": active,
        "cancelled_actions": cancelled_actions,
        "cancelled_tasks": cancelled_tasks,
        "ts": now_iso,
    }
