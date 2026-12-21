"""مرسل الرسائل الصادرة (Event-Driven Dispatcher) لقراءة outbound_messages ودفعها دون Polling خامل."""

import asyncio
import contextlib
import json
from datetime import UTC, datetime

from sqlalchemy import select

from app.core.safety.logging_filter import logger
from app.core.ws.connection_manager import connection_manager
from app.core.ws.protocol import make_envelope
from app.db.base import async_session_factory
from app.db.models import OutboundMessage


class OutboundDispatcher:
    """مهمة خلفية مدفوعة بالأحداث (asyncio.Event) تدفع الرسائل المعلقة فوراً بدون استعلام DB أثناء الخمول."""

    def __init__(self, safety_sweep_seconds: float = 30.0) -> None:
        self.safety_sweep_seconds = safety_sweep_seconds
        self.running = False
        self._task: asyncio.Task[None] | None = None
        self._wake_event = asyncio.Event()

    def notify(self) -> None:
        """إيقاظ المرسل فوراً عند إدراج رسالة صادرة أو اتصال جهاز."""
        self._wake_event.set()

    def start(self) -> None:
        if not self.running:
            self.running = True
            connection_manager.set_on_wake(self.notify)
            self._task = asyncio.create_task(self._run_loop(), name="sanad_outbound_dispatcher")
            self._wake_event.set()
            logger.info("outbound_dispatcher_started")

    def stop(self) -> None:
        self.running = False
        self._wake_event.set()
        if self._task:
            self._task.cancel()
            logger.info("outbound_dispatcher_stopped")

    async def _run_loop(self) -> None:
        while self.running:
            try:
                # لا نستعلم قاعدة البيانات إطلاقاً إذا لم يكن هناك أي جهاز متصل
                if connection_manager.has_connections():
                    await self.dispatch_pending()
                self._wake_event.clear()
                if connection_manager.has_connections():
                    with contextlib.suppress(TimeoutError):
                        await asyncio.wait_for(
                            self._wake_event.wait(),
                            timeout=self.safety_sweep_seconds,
                        )
                else:
                    # نوم كامل (0 استعلامات DB) حتى يتصل جهاز أو تصل إشارة
                    await self._wake_event.wait()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("dispatcher_cycle_error", error=str(e))
                await asyncio.sleep(1.0)

    async def dispatch_pending(self) -> int:
        """جلب وإرسال الرسائل المعلقة للأجهزة المتصلة حالياً فقط."""
        connected_ids = connection_manager.connected_device_ids()
        if not connected_ids:
            return 0

        count = 0
        async with async_session_factory() as session:
            stmt = (
                select(OutboundMessage)
                .where(
                    OutboundMessage.delivered_at.is_(None),
                    OutboundMessage.device_id.in_(connected_ids),
                )
                .order_by(OutboundMessage.seq.asc())
                .limit(50)
            )
            result = await session.execute(stmt)
            pending_messages = result.scalars().all()

            for msg in pending_messages:
                if connection_manager.is_connected(msg.device_id):
                    payload = json.loads(msg.payload_json)
                    env = make_envelope(
                        msg_type=msg.type,
                        payload=payload,
                        seq=msg.seq,
                    )
                    sent = await connection_manager.send_json(msg.device_id, env)
                    if sent:
                        msg.delivered_at = datetime.now(UTC).isoformat()
                        count += 1

            if count > 0:
                await session.commit()

        return count


dispatcher = OutboundDispatcher()
