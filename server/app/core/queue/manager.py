"""طابور المهام الدائم (Durable Task Queue) المدعوم بـ SQLite WAL.

يضمن:
1. الاستئناف التلقائي بعد إعادة تشغيل الخادم (recover_interrupted_tasks).
2. الإلغاء الفوري بزر واحد (cancel_task) مع إيقاف مهمة asyncio الحية.
3. منع التكرار الحتمي عبر idempotency_key فريد في قاعدة البيانات.
4. عدم وجود Polling عدواني: يستيقظ العامل فورياً عبر asyncio.Event.
"""

import asyncio
import contextlib
import json
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.core.safety.logging_filter import logger
from app.core.ws.connection_manager import connection_manager
from app.core.ws.protocol import make_envelope
from app.db.base import async_session_factory
from app.db.models import AgentTask

TaskExecutor = Callable[[AgentTask], Awaitable[dict[str, Any]]]


class DurableTaskQueue:
    """مدير طابور المهام الدائم للوكيل."""

    def __init__(self, max_concurrency: int = 4) -> None:
        self._max_concurrency = max_concurrency
        self._wake_event = asyncio.Event()
        self._running = False
        self._loop_task: asyncio.Task[None] | None = None
        self._active_tasks: dict[str, asyncio.Task[None]] = {}
        self._sem: asyncio.Semaphore | None = None
        self._executor: TaskExecutor | None = None

    def set_executor(self, executor: TaskExecutor) -> None:
        """تسجيل دالة تنفيذ المهام (مثل agent_runner)."""
        self._executor = executor

    async def start(self) -> None:
        """بدء عامل الطابور واستئناف المهام التي انقطعت بسبب إعادة التشغيل."""
        if self._running:
            return
        self._running = True
        self._sem = asyncio.Semaphore(self._max_concurrency)
        recovered = await self.recover_interrupted_tasks()
        if recovered > 0:
            logger.info("durable_queue_recovered_tasks", count=recovered)
        self._loop_task = asyncio.create_task(self._worker_loop(), name="sanad_task_queue")
        self._wake_event.set()
        logger.info("durable_queue_started")

    async def stop(self) -> None:
        """إيقاف عامل الطابور وإلغاء المهام الجارية بنظافة عند إغلاق الخادم."""
        self._running = False
        self._wake_event.set()
        if self._loop_task:
            self._loop_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._loop_task
            self._loop_task = None
        for task in list(self._active_tasks.values()):
            task.cancel()
        if self._active_tasks:
            await asyncio.gather(*self._active_tasks.values(), return_exceptions=True)
        self._active_tasks.clear()
        logger.info("durable_queue_stopped")

    async def recover_interrupted_tasks(self) -> int:
        """إعادة المهام التي توقفت في حالة RUNNING بسبب إعادة التشغيل إلى QUEUED."""
        async with async_session_factory() as session:
            stmt = (
                update(AgentTask)
                .where(
                    AgentTask.status == "RUNNING",
                    AgentTask.attempt_count < AgentTask.max_attempts,
                )
                .values(status="QUEUED", started_at=None)
            )
            res = await session.execute(stmt)
            # المهام التي استنفدت محاولاتها تُعلَّم كفاشلة بوضوح (لا فشل صامت)
            fail_stmt = (
                update(AgentTask)
                .where(
                    AgentTask.status == "RUNNING",
                    AgentTask.attempt_count >= AgentTask.max_attempts,
                )
                .values(
                    status="FAILED",
                    error="توقفت المهمة عدة مرات بعد إعادة التشغيل",
                    completed_at=datetime.now(UTC).isoformat(),
                )
            )
            await session.execute(fail_stmt)
            await session.commit()
            return int(getattr(res, "rowcount", 0) or 0)

    async def enqueue(
        self,
        device_id: str,
        kind: str,
        payload: dict[str, Any],
        idempotency_key: str | None = None,
    ) -> tuple[AgentTask, bool]:
        """إدراج مهمة جديدة في الطابور الدائم مع منع التكرار. يعيد (المهمة, هل_هي_جديدة)."""
        idem_key = idempotency_key or f"idem_{uuid.uuid4().hex}"
        now_iso = datetime.now(UTC).isoformat()

        async with async_session_factory() as session:
            existing_stmt = select(AgentTask).where(AgentTask.idempotency_key == idem_key)
            existing_res = await session.execute(existing_stmt)
            existing = existing_res.scalar_one_or_none()
            if existing is not None:
                return existing, False

            task_row = AgentTask(
                id=f"tsk_{uuid.uuid4().hex[:16]}",
                idempotency_key=idem_key,
                device_id=device_id,
                kind=kind,
                status="QUEUED",
                payload_json=json.dumps(payload, ensure_ascii=False),
                attempt_count=0,
                max_attempts=3,
                created_at=now_iso,
            )
            session.add(task_row)
            try:
                await session.commit()
            except IntegrityError:
                await session.rollback()
                existing_res = await session.execute(existing_stmt)
                found = existing_res.scalar_one()
                return found, False

        self._wake_event.set()
        return task_row, True

    async def cancel(self, task_id: str, device_id: str | None = None) -> bool:
        """إلغاء مهمة معلّقة أو جارية فوراً وإشعار العميل."""
        now_iso = datetime.now(UTC).isoformat()
        async with async_session_factory() as session:
            stmt = select(AgentTask).where(AgentTask.id == task_id)
            if device_id:
                stmt = stmt.where(AgentTask.device_id == device_id)
            res = await session.execute(stmt)
            task_row = res.scalar_one_or_none()
            if not task_row or task_row.status in ("COMPLETED", "FAILED", "CANCELLED"):
                return False

            task_row.status = "CANCELLED"
            task_row.cancelled_at = now_iso
            await session.commit()
            target_dev = task_row.device_id

        running_task = self._active_tasks.get(task_id)
        if running_task and not running_task.done():
            running_task.cancel()

        await connection_manager.send_json(
            target_dev,
            make_envelope(
                "agent_status",
                {"task_id": task_id, "stage": "cancelled", "message": "تم إلغاء المهمة"},
            ),
        )
        return True

    async def cancel_all_for_device(self, device_id: str) -> int:
        """إلغاء جميع المهام الجارية والمعلقة لجهاز محدد."""
        async with async_session_factory() as session:
            stmt = select(AgentTask.id).where(
                AgentTask.device_id == device_id,
                AgentTask.status.in_(("QUEUED", "RUNNING")),
            )
            res = await session.execute(stmt)
            ids = list(res.scalars().all())
        count = 0
        for tid in ids:
            if await self.cancel(tid, device_id=device_id):
                count += 1
        return count

    async def get_task(self, task_id: str) -> AgentTask | None:
        async with async_session_factory() as session:
            res = await session.execute(select(AgentTask).where(AgentTask.id == task_id))
            return res.scalar_one_or_none()

    async def _worker_loop(self) -> None:
        """حلقة استهلاك المهام بالاستيقاظ الفوري (بدون Polling مستمر)."""
        while self._running:
            try:
                dispatched = await self.process_pending_once()
                if dispatched == 0:
                    self._wake_event.clear()
                    with contextlib.suppress(TimeoutError):
                        await asyncio.wait_for(self._wake_event.wait(), timeout=30.0)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("durable_queue_loop_error", error=str(e))
                await asyncio.sleep(1.0)

    async def process_pending_once(self) -> int:
        """سحب المهام الجاهزة وتشغيلها ضمن حد التوازي."""
        if not self._executor:
            return 0
        if self._sem is None:
            self._sem = asyncio.Semaphore(self._max_concurrency)

        async with async_session_factory() as session:
            stmt = (
                select(AgentTask)
                .where(AgentTask.status == "QUEUED")
                .order_by(AgentTask.created_at.asc())
                .limit(self._max_concurrency)
            )
            res = await session.execute(stmt)
            queued_rows = list(res.scalars().all())

        dispatched = 0
        for row in queued_rows:
            if row.id in self._active_tasks:
                continue
            claimed = await self._claim_task(row.id)
            if claimed is None:
                continue
            t = asyncio.create_task(self._run_claimed_task(claimed), name=f"task_{claimed.id}")
            self._active_tasks[claimed.id] = t
            dispatched += 1
        return dispatched

    async def _claim_task(self, task_id: str) -> AgentTask | None:
        """حجز المهمة ذرياً لمنع التنفيذ المزدوج."""
        now_iso = datetime.now(UTC).isoformat()
        async with async_session_factory() as session:
            stmt = (
                update(AgentTask)
                .where(AgentTask.id == task_id, AgentTask.status == "QUEUED")
                .values(
                    status="RUNNING",
                    started_at=now_iso,
                    attempt_count=AgentTask.attempt_count + 1,
                )
            )
            res = await session.execute(stmt)
            await session.commit()
            if (getattr(res, "rowcount", 0) or 0) != 1:
                return None
            row_res = await session.execute(select(AgentTask).where(AgentTask.id == task_id))
            return row_res.scalar_one_or_none()

    async def _run_claimed_task(self, task_row: AgentTask) -> None:
        assert self._sem is not None
        assert self._executor is not None
        try:
            async with self._sem:
                result = await self._executor(task_row)
            now_iso = datetime.now(UTC).isoformat()
            async with async_session_factory() as session:
                await session.execute(
                    update(AgentTask)
                    .where(AgentTask.id == task_row.id, AgentTask.status == "RUNNING")
                    .values(
                        status="COMPLETED",
                        result_json=json.dumps(result, ensure_ascii=False),
                        completed_at=now_iso,
                    )
                )
                await session.commit()
        except asyncio.CancelledError:
            now_iso = datetime.now(UTC).isoformat()
            async with async_session_factory() as session:
                await session.execute(
                    update(AgentTask)
                    .where(AgentTask.id == task_row.id, AgentTask.status == "RUNNING")
                    .values(status="CANCELLED", cancelled_at=now_iso)
                )
                await session.commit()
            raise
        except Exception as e:
            err_msg = f"{type(e).__name__}: {e}"
            logger.error("durable_task_failed", task_id=task_row.id, error=err_msg)
            now_iso = datetime.now(UTC).isoformat()
            async with async_session_factory() as session:
                await session.execute(
                    update(AgentTask)
                    .where(AgentTask.id == task_row.id, AgentTask.status == "RUNNING")
                    .values(
                        status="FAILED",
                        error=err_msg[:500],
                        completed_at=now_iso,
                    )
                )
                await session.commit()
            # لا فشل صامت: إرسال رسالة خطأ مفهومة للعميل مع إمكانية إعادة المحاولة
            await connection_manager.send_json(
                task_row.device_id,
                make_envelope(
                    "error",
                    {
                        "code": "TASK_FAILED",
                        "task_id": task_row.id,
                        "message": "تعذر إكمال الطلب. يمكنك المحاولة مرة أخرى.",
                        "detail": err_msg[:200],
                        "retryable": True,
                    },
                ),
            )
        finally:
            self._active_tasks.pop(task_row.id, None)
            self._wake_event.set()


task_queue = DurableTaskQueue()
