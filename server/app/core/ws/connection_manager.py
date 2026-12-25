"""مدير اتصالات WebSocket النشطة ودعم استئناف الجلسات والبث اللحظي."""

import asyncio
import contextlib
import json
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from fastapi import WebSocket
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.safety.logging_filter import logger
from app.core.ws.protocol import make_envelope
from app.db.models import Device, OutboundMessage


class ConnectionManager:
    """إدارة اتصالات WebSocket النشطة للأجهزة والويب."""

    def __init__(self) -> None:
        self.active_connections: dict[str, WebSocket] = {}
        self.locks: dict[str, asyncio.Lock] = {}
        self._on_wake: Callable[[], None] | None = None

    def set_on_wake(self, callback: Callable[[], None]) -> None:
        """تسجيل دالة إيقاظ OutboundDispatcher عند الاتصال أو الإدراج."""
        self._on_wake = callback

    def _notify_dispatcher(self) -> None:
        if self._on_wake:
            self._on_wake()

    def _get_lock(self, device_id: str) -> asyncio.Lock:
        if device_id not in self.locks:
            self.locks[device_id] = asyncio.Lock()
        return self.locks[device_id]

    def has_connections(self) -> bool:
        return bool(self.active_connections)

    def connected_device_ids(self) -> list[str]:
        return list(self.active_connections.keys())

    async def connect(self, device_id: str, websocket: WebSocket) -> None:
        """تسجيل اتصال جهاز جديد وإغلاق أي اتصال قديم لنفس الجهاز."""
        await websocket.accept()
        old_ws = self.active_connections.get(device_id)
        if old_ws:
            with contextlib.suppress(Exception):
                await old_ws.close(code=1000, reason="New connection opened")
        self.active_connections[device_id] = websocket
        self._notify_dispatcher()
        logger.info("device_ws_connected", device_id=device_id)

    def disconnect(self, device_id: str, websocket: WebSocket) -> None:
        """إزالة الاتصال عند إغلاقه."""
        if self.active_connections.get(device_id) == websocket:
            del self.active_connections[device_id]
            logger.info("device_ws_disconnected", device_id=device_id)

    def is_connected(self, device_id: str) -> bool:
        """هل الجهاز متصل حالياً عبر WebSocket؟"""
        return device_id in self.active_connections

    async def send_json(self, device_id: str, data: dict[str, Any]) -> bool:
        """إرسال حمولة JSON للجهاز المتصل بشكل آمن ومتزامن."""
        ws = self.active_connections.get(device_id)
        if not ws:
            return False

        lock = self._get_lock(device_id)
        async with lock:
            try:
                await ws.send_text(json.dumps(data, ensure_ascii=False))
                return True
            except Exception as e:
                logger.error("ws_send_failed", device_id=device_id, error=str(e))
                return False

    async def broadcast_json(self, data: dict[str, Any]) -> int:
        """بث رسالة JSON لكافة الأجهزة المتصلة حالياً."""
        count = 0
        for dev_id in list(self.active_connections.keys()):
            if await self.send_json(dev_id, data):
                count += 1
        return count

    async def enqueue_and_send(
        self,
        session: AsyncSession,
        device_id: str,
        msg_type: str,
        payload: dict[str, Any],
    ) -> OutboundMessage | None:
        """إضافة رسالة إلى outbound_messages للأجهزة المقترنة ثم إرسالها فوراً، مع دعم web_owner مباشرة."""
        now_iso = datetime.now(UTC).isoformat()

        # جلسة الويب (web_owner) أو أي جهاز غير مسجل في جدول devices لا يُكتب في outbound_messages (تجنب FK error)
        device_exists = False
        if device_id and device_id != "web_owner":
            res = await session.execute(select(Device.id).where(Device.id == device_id))
            device_exists = res.scalar_one_or_none() is not None

        if not device_exists:
            await session.commit()
            await self.send_json(device_id, make_envelope(msg_type=msg_type, payload=payload))
            return None

        outbound = OutboundMessage(
            device_id=device_id,
            type=msg_type,
            payload_json=json.dumps(payload, ensure_ascii=False),
            created_at=now_iso,
        )
        session.add(outbound)
        await session.flush()  # للحصول على seq

        envelope = make_envelope(
            msg_type=msg_type,
            payload=payload,
            seq=outbound.seq,
        )

        sent = await self.send_json(device_id, envelope)
        if sent:
            outbound.delivered_at = datetime.now(UTC).isoformat()
        await session.commit()
        if not sent:
            self._notify_dispatcher()

        return outbound


connection_manager = ConnectionManager()
