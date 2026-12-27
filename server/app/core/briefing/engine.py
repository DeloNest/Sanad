"""محرك توليد الملخصات الذكية والإيجاز الصباحي والمسائي الموحّد (Unified Smart Briefing).

يجمع في موجز واحد هادئ ومنظّم:
- رسائل الإشعارات والمكالمات الفائتة (من جهاز Android)
- محادثات واتساب غير المقروءة (من جسر واتساب المباشر إن كان متصلاً)
- المواعيد القادمة خلال 24 ساعة (من التقويم المحلي + Google/Microsoft)
- الروتينات التلقائية النشطة
"""

import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.safety.logging_filter import logger
from app.core.ws.connection_manager import connection_manager
from app.db.base import async_session_factory
from app.db.models import Briefing, Contact, Event, Job


async def _collect_whatsapp_unread() -> list[dict[str, Any]]:
    """جلب سريع للمحادثات غير المقروءة من جسر واتساب المباشر إن كان متصلاً (بدون تعطيل)."""
    try:
        from app.core.channels.whatsapp_bridge import whatsapp_bridge

        st = await whatsapp_bridge.get_status(auto_start=False)
        if not st.get("connected"):
            return []
        chats_resp = await whatsapp_bridge.list_chats(limit=15)
        chats = chats_resp.get("chats") if isinstance(chats_resp, dict) else []
        if not isinstance(chats, list):
            return []
        unread: list[dict[str, Any]] = []
        for c in chats:
            if not isinstance(c, dict):
                continue
            unread_cnt = int(c.get("unread_count") or c.get("unreadCount") or 0)
            if unread_cnt > 0:
                unread.append(
                    {
                        "name": str(c.get("name") or c.get("phone") or c.get("jid") or "محادثة"),
                        "unread": unread_cnt,
                        "last_message": str(c.get("last_message") or c.get("lastMessage") or "")[
                            :120
                        ],
                    }
                )
        return unread[:8]
    except Exception:  # noqa: BLE001
        return []


async def generate_briefing(
    kind: str = "morning",
    hours_lookback: int = 24,
    session: AsyncSession | None = None,
) -> Briefing:
    """توليد الإيجاز الموحد للأحداث والرسائل وواتساب والتقويم وتصنيفها حتمياً بالدرجة."""
    now = datetime.now(UTC)
    now_iso = now.isoformat()
    cutoff = (now - timedelta(hours=hours_lookback)).isoformat()
    next_24h = (now + timedelta(hours=24)).isoformat()

    async def _generate(s: AsyncSession) -> Briefing:
        # 1. استرجاع الأحداث الحديثة
        stmt = (
            select(Event, Contact)
            .outerjoin(Contact, Event.sender_contact_id == Contact.id)
            .where(Event.occurred_at >= cutoff)
            .where(Event.source != "calendar")
            .order_by(Event.occurred_at.desc())
        )
        res = await s.execute(stmt)
        rows = res.all()

        threads: dict[str, list[tuple[Event, Contact | None]]] = {}
        for ev, cnt in rows:
            th_key = ev.thread_key or ev.id
            threads.setdefault(th_key, []).append((ev, cnt))

        # 2. حساب الدرجات الحتمية (Deterministic Scoring)
        scored_threads: list[dict[str, Any]] = []
        for th_key, items in threads.items():
            first_ev, contact = items[0]
            score = 0

            is_high_priority = contact and contact.priority == "high"
            is_family = contact and contact.relation in [
                "family",
                "أهل",
                "والد",
                "والدة",
                "أخ",
                "أخت",
            ]

            if is_high_priority:
                score += 100
            if first_ev.source == "missed_call":
                score += 50
                if is_high_priority:
                    score += 50
            if any(ev.reply_capable == 1 for ev, _ in items):
                score += 30
            if is_family:
                score += 25

            scored_threads.append(
                {
                    "thread_key": th_key,
                    "score": score,
                    "items": items,
                    "is_family": is_family,
                    "is_high_priority": is_high_priority,
                }
            )

        scored_threads.sort(key=lambda x: int(x["score"]), reverse=True)

        # 3. توزيع البنود في الأقسام المحددة
        urgent_family = []
        needs_reply = []
        missed_calls = []
        info_items = []
        all_event_ids: list[str] = []

        for th in scored_threads:
            th_items: list[tuple[Event, Contact | None]] = th["items"]
            th_first_ev, _ = th_items[0]
            all_event_ids.extend([e.id for e, _ in th_items])

            sender_label = th_first_ev.sender_name or "جهة اتصال"
            summary_item = {
                "thread_key": th["thread_key"],
                "sender": sender_label,
                "app": th_first_ev.app_package or th_first_ev.source,
                "count": len(th_items),
                "latest_text": th_first_ev.content or "",
                "time": th_first_ev.occurred_at,
                "event_ids": [e.id for e, _ in th_items],
            }

            if th["is_family"] or (th["is_high_priority"] and th["score"] >= 100):
                urgent_family.append(summary_item)
            elif th_first_ev.source == "missed_call":
                missed_calls.append(summary_item)
            elif any(e.reply_capable == 1 for e, _ in th_items):
                needs_reply.append(summary_item)
            else:
                info_items.append(summary_item)

        # 4. جلب مواعيد اليوم القادمة + محادثات واتساب غير المقروءة + الروتينات النشطة
        cal_stmt = (
            select(Event)
            .where(Event.source == "calendar")
            .where(Event.occurred_at >= now_iso)
            .where(Event.occurred_at <= next_24h)
            .order_by(Event.occurred_at.asc())
            .limit(8)
        )
        cal_rows = list((await s.execute(cal_stmt)).scalars().all())
        upcoming_calendar = [
            {"title": c.content or "موعد", "start_time": c.occurred_at} for c in cal_rows
        ]
        wa_unread = await _collect_whatsapp_unread()
        routines_count = int(
            (
                await s.scalar(
                    select(func.count(Job.id)).where(
                        Job.kind == "routine",
                        Job.status == "PENDING",
                    )
                )
            )
            or 0
        )

        # 5. بناء النص المقروء بأسلوب تحريري رسمي نظيف (بدون رموز تعبيرية)
        header_title = (
            "الإيجاز الصباحي"
            if kind == "morning"
            else ("إيجاز فوري" if kind == "on_demand" else "ملخص المساء والأحداث")
        )
        lines = [f"**{header_title}** — {now.strftime('%Y-%m-%d %H:%M')} UTC\n"]

        if upcoming_calendar:
            lines.append("**مواعيد الـ 24 ساعة القادمة:**")
            for item in upcoming_calendar:
                lines.append(f"- {item['title']} ({item['start_time'][:16].replace('T', ' ')})")
            lines.append("")

        if urgent_family:
            lines.append("**عاجل والعائلة:**")
            for item in urgent_family:
                lines.append(f"- {item['sender']} ({item['app']}): {item['latest_text']}")
            lines.append("")

        if wa_unread:
            lines.append("**محادثات واتساب غير مقروءة:**")
            for item in wa_unread:
                preview = f": {item['last_message']}" if item["last_message"] else ""
                lines.append(f"- {item['name']} ({item['unread']} غير مقروءة){preview}")
            lines.append("")

        if missed_calls:
            lines.append("**مكالمات فائتة:**")
            for item in missed_calls:
                lines.append(f"- {item['sender']}: {item['count']} مكالمة لم يُرد عليها")
            lines.append("")

        if needs_reply:
            lines.append("**رسائل بانتظار الرد:**")
            for item in needs_reply:
                lines.append(f"- {item['sender']} ({item['app']}): {item['latest_text']}")
            lines.append("")

        if info_items:
            lines.append("**إشعارات ومعلومات أخرى:**")
            for item in info_items[:5]:
                lines.append(f"- {item['sender']}: {item['latest_text']}")
            lines.append("")

        if routines_count > 0:
            lines.append(f"الروتينات التلقائية النشطة حالياً: {routines_count}.")
            lines.append("")

        if not (
            upcoming_calendar
            or urgent_family
            or wa_unread
            or missed_calls
            or needs_reply
            or info_items
        ):
            lines.append("لا توجد أحداث أو رسائل معلقة جديدة. جدولك هادئ حالياً.")

        rendered_text = "\n".join(lines).strip()

        # 6. حفظ الإيجاز في جدول briefings
        briefing_id = f"brf_{uuid.uuid4().hex[:16]}"
        briefing = Briefing(
            id=briefing_id,
            kind=kind,
            generated_at=now_iso,
            event_ids_json=json.dumps(all_event_ids, ensure_ascii=False),
            payload_json=json.dumps(
                {
                    "upcoming_calendar": upcoming_calendar,
                    "whatsapp_unread": wa_unread,
                    "urgent_family": urgent_family,
                    "missed_calls": missed_calls,
                    "needs_reply": needs_reply,
                    "info_items": info_items,
                    "routines_count": routines_count,
                },
                ensure_ascii=False,
            ),
            rendered_text=rendered_text,
        )
        s.add(briefing)
        await s.commit()

        # 7. إدراج الإيجاز في outbound_messages لكل جهاز نشط
        from app.db.models import Device

        dev_res = await s.execute(select(Device.id).where(Device.revoked_at.is_(None)))
        active_device_ids = list(dev_res.scalars().all())
        briefing_payload = {
            "text": rendered_text,
            "tts_ok": True,
            "is_briefing": True,
            "briefing_id": briefing_id,
        }
        for dev_id in active_device_ids:
            await connection_manager.enqueue_and_send(
                session=s,
                device_id=dev_id,
                msg_type="assistant_message",
                payload=briefing_payload,
            )
        logger.info("briefing_generated_success", briefing_id=briefing_id, kind=kind)

        return briefing

    if session:
        return await _generate(session)

    async with async_session_factory() as sess:
        b = await _generate(sess)
        await sess.commit()
        return b
