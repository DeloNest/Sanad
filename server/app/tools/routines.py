"""أدوات الروتين التلقائي والمهام المتكررة واقتراح المهارات القابلة لإعادة الاستخدام."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field

from app.core.scheduler.nl_parser import parse_natural_schedule
from app.db.base import async_session_factory
from app.db.models import Job, SkillProposal
from app.tools.base import BaseTool


class ScheduleRoutineArgs(BaseModel):
    title: str = Field(
        ..., min_length=2, max_length=120, description="عنوان مختصر للروتين التلقائي"
    )
    schedule_text: str = Field(
        ...,
        min_length=2,
        max_length=160,
        description="توقيت وتكرار الروتين بلغة طبيعية (مثل: كل يوم الساعة 8 صباحاً، أو كل أحد 9 صباحاً)",
    )
    prompt: str = Field(
        ...,
        min_length=4,
        max_length=2000,
        description="التعليمات الدقيقة التي سينفذها سند تلقائياً عند كل تشغيل (مثل: لخص لي الإيميلات ورسائل واتساب غير المقروءة)",
    )


class ScheduleRoutineTool(BaseTool):
    name: str = "schedule_routine"
    description: str = (
        "إنشاء روتين تلقائي ذكي يعمل في الخلفية حسب الجدول (يومياً أو أسبوعياً أو مرة واحدة) "
        "وينفّذ مهمة كاملة بالذكاء الاصطناعي ويرسل نتيجتها للمستخدم."
    )
    risk_tier: int = 1
    executor: str = "server"
    returns_untrusted: bool = False
    args_model: type[BaseModel] = ScheduleRoutineArgs

    async def run(self, args: BaseModel, ctx: dict[str, Any]) -> dict[str, Any]:
        assert isinstance(args, ScheduleRoutineArgs)
        parsed = parse_natural_schedule(args.schedule_text)
        now_iso = datetime.now(UTC).isoformat()
        job_id = f"rtn_{uuid.uuid4().hex[:14]}"
        payload = {
            "title": args.title.strip(),
            "prompt": args.prompt.strip(),
            "device_id": ctx.get("device_id", "web_owner"),
            "recurrence": parsed.recurrence,
            "summary_ar": parsed.summary_ar,
        }
        async with async_session_factory() as session:
            session.add(
                Job(
                    id=job_id,
                    kind="routine",
                    run_at=parsed.run_at_iso,
                    payload_json=json.dumps(payload, ensure_ascii=False),
                    status="scheduled",
                    created_at=now_iso,
                )
            )
            await session.commit()
        return {
            "ok": True,
            "job_id": job_id,
            "title": payload["title"],
            "run_at": parsed.run_at_iso,
            "recurrence": parsed.recurrence,
            "summary_ar": parsed.summary_ar,
            "message": f"تم إنشاء الروتين «{payload['title']}» ({parsed.summary_ar}) بنجاح.",
        }


class ProposeSkillArgs(BaseModel):
    name: str = Field(..., min_length=2, max_length=100, description="اسم المهارة القابلة للتكرار")
    description: str = Field(
        ..., min_length=4, max_length=500, description="ماذا تنجز هذه المهارة ومتى تُستخدم"
    )
    steps: list[str] = Field(
        ...,
        min_length=1,
        max_length=15,
        description="الخطوات المختصرة المنظمة التي يتبعها سند عند تنفيذ هذه المهارة",
    )


class ProposeSkillTool(BaseTool):
    name: str = "propose_skill"
    description: str = (
        "اقتراح مهارة جديدة قابلة لإعادة الاستخدام بناءً على مهمة ناجحة؛ "
        "تُحفظ بحالة «بانتظار الاعتماد» ولا تُفعّل في سياق الوكيل إلا بعد موافقة المستخدم الصريحة."
    )
    risk_tier: int = 1
    executor: str = "server"
    returns_untrusted: bool = False
    args_model: type[BaseModel] = ProposeSkillArgs

    async def run(self, args: BaseModel, ctx: dict[str, Any]) -> dict[str, Any]:
        assert isinstance(args, ProposeSkillArgs)
        now_iso = datetime.now(UTC).isoformat()
        skill_id = f"skl_{uuid.uuid4().hex[:14]}"
        steps_payload = [
            {"step": i + 1, "instruction": s.strip()} for i, s in enumerate(args.steps) if s.strip()
        ]
        async with async_session_factory() as session:
            session.add(
                SkillProposal(
                    id=skill_id,
                    name=args.name.strip(),
                    description=args.description.strip(),
                    steps_json=json.dumps(steps_payload, ensure_ascii=False),
                    source="agent_proposal",
                    status="PENDING_APPROVAL",
                    created_at=now_iso,
                )
            )
            await session.commit()
        return {
            "ok": True,
            "skill_id": skill_id,
            "status": "PENDING_APPROVAL",
            "message": f"اقترحتُ مهارة «{args.name.strip()}» ويمكنك مراجعتها واعتمادها من قسم «المهام والملفات ← المهارات».",
        }
