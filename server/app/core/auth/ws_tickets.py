"""تذاكر مصادقة WebSocket أحادية الاستخدام وقصيرة العمر (منع تمرير JWT في عناوين URL)."""

import secrets
import time

WS_TICKET_TTL_S = 30.0
_WS_TICKETS: dict[str, tuple[str, float]] = {}


def _prune_expired(now: float) -> None:
    expired = [k for k, (_, exp) in _WS_TICKETS.items() if exp <= now]
    for k in expired:
        _WS_TICKETS.pop(k, None)


def issue_ws_ticket(actor_id: str, ttl_s: float = WS_TICKET_TTL_S) -> tuple[str, int]:
    """إصدار تذكرة WebSocket عشوائية صالحة لاستخدام واحد فقط."""
    now = time.monotonic()
    _prune_expired(now)
    ticket = secrets.token_urlsafe(24)
    _WS_TICKETS[ticket] = (actor_id, now + ttl_s)
    return ticket, int(ttl_s)


def consume_ws_ticket(ticket: str) -> str | None:
    """استهلاك التذكرة ذرياً وإرجاع معرف الجهاز/المالك إن كانت صالحة وغير منتهية."""
    now = time.monotonic()
    entry = _WS_TICKETS.pop(ticket, None)
    _prune_expired(now)
    if entry is None:
        return None
    actor_id, exp = entry
    if exp <= now:
        return None
    return actor_id
