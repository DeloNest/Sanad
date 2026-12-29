"""أدوات إدارة التقويم والمواعيد (Calendar Tools) مع مزامنة حقيقية لـ Google Calendar وMicrosoft Graph.

تتصل تلقائياً بـ Google Calendar API أو Microsoft Graph API عند ربط OAuth2،
وتحتفظ بنسخة محلية احتياطية في SQLite لضمان العمل السلس في كل الحالات.
"""

import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.oauth_connect import get_valid_oauth_access_token
from app.core.hitl.engine import HITLEngine
from app.core.safety.logging_filter import logger
from app.core.safety.sanitize import wrap_untrusted
from app.db.base import async_session_factory
from app.db.models import Event
from app.tools.base import BaseTool


async def _fetch_google_calendar_events(
    session: AsyncSession,
    now_iso: str,
    cutoff_iso: str,
) -> list[dict[str, Any]]:
    tok = await get_valid_oauth_access_token(session, "google")
    if not tok:
        return []
    access_token, account_email = tok
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.get(
                "https://www.googleapis.com/calendar/v3/calendars/primary/events",
                headers={"Authorization": f"Bearer {access_token}"},
                params={
                    "timeMin": now_iso,
                    "timeMax": cutoff_iso,
                    "singleEvents": "true",
                    "orderBy": "startTime",
                    "maxResults": 30,
                },
            )
            if resp.status_code != 200:
                return []
            items = resp.json().get("items") or []
            out: list[dict[str, Any]] = []
            for item in items:
                ev_id = str(item.get("id", ""))
                summary = str(item.get("summary") or "موعد بدون عنوان")
                start = item.get("start", {})
                start_time = str(start.get("dateTime") or start.get("date") or "")
                end = item.get("end", {})
                end_time = str(end.get("dateTime") or end.get("date") or "")
                out.append(
                    {
                        "id": f"gcal_{ev_id}",
                        "source": "google_calendar",
                        "account": account_email,
                        "title": wrap_untrusted(summary, "google_calendar", ev_id),
                        "start_time": start_time,
                        "end_time": end_time,
                        "location": wrap_untrusted(
                            str(item.get("location") or ""), "google_calendar", ev_id
                        )
                        if item.get("location")
                        else "",
                    }
                )
            return out
    except Exception as exc:  # noqa: BLE001
        logger.warning("google_calendar_fetch_failed", error=str(exc))
        return []


async def _fetch_microsoft_calendar_events(
    session: AsyncSession,
    now_iso: str,
    cutoff_iso: str,
) -> list[dict[str, Any]]:
    tok = await get_valid_oauth_access_token(session, "microsoft")
    if not tok:
        return []
    access_token, account_email = tok
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.get(
                "https://graph.microsoft.com/v1.0/me/calendarview",
                headers={"Authorization": f"Bearer {access_token}"},
                params={
                    "startDateTime": now_iso,
                    "endDateTime": cutoff_iso,
                    "$orderby": "start/dateTime",
                    "$top": 30,
                },
            )
            if resp.status_code != 200:
                return []
            items = resp.json().get("value") or []
            out: list[dict[str, Any]] = []
            for item in items:
                ev_id = str(item.get("id", ""))
                summary = str(item.get("subject") or "موعد بدون عنوان")
                start_time = str((item.get("start") or {}).get("dateTime") or "")
                end_time = str((item.get("end") or {}).get("dateTime") or "")
                loc = str(((item.get("location") or {}).get("displayName")) or "")
                out.append(
                    {
                        "id": f"mscal_{ev_id[:16]}",
                        "source": "microsoft_calendar",
                        "account": account_email,
                        "title": wrap_untrusted(summary, "microsoft_calendar", ev_id[:16]),
                        "start_time": start_time,
                        "end_time": end_time,
                        "location": wrap_untrusted(loc, "microsoft_calendar", ev_id[:16])
                        if loc
                        else "",
                    }
                )
            return out
    except Exception as exc:  # noqa: BLE001
        logger.warning("microsoft_calendar_fetch_failed", error=str(exc))
        return []


async def _create_cloud_calendar_event(
    session: AsyncSession,
    params: "CalendarCreateArgs",
) -> tuple[str, str] | None:
    """إنشاء الموعد مباشرة في Google Calendar أو Microsoft Graph إن كان أحدهما مربوطاً."""
    g_tok = await get_valid_oauth_access_token(session, "google")
    if g_tok:
        access_token, _ = g_tok
        body: dict[str, Any] = {
            "summary": params.title,
            "start": {"dateTime": params.start_time},
            "end": {"dateTime": params.end_time},
        }
        if params.description:
            body["description"] = params.description
        if params.attendees:
            body["attendees"] = [{"email": em} for em in params.attendees]
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    "https://www.googleapis.com/calendar/v3/calendars/primary/events",
                    headers={"Authorization": f"Bearer {access_token}"},
                    json=body,
                )
                if resp.status_code in (200, 201):
                    data = resp.json()
                    return "google_calendar", str(data.get("id", ""))
        except Exception as exc:  # noqa: BLE001
            logger.warning("google_calendar_create_failed", error=str(exc))

    ms_tok = await get_valid_oauth_access_token(session, "microsoft")
    if ms_tok:
        access_token, _ = ms_tok
        ms_body: dict[str, Any] = {
            "subject": params.title,
            "start": {"dateTime": params.start_time, "timeZone": "UTC"},
            "end": {"dateTime": params.end_time, "timeZone": "UTC"},
        }
        if params.description:
            ms_body["body"] = {"contentType": "Text", "content": params.description}
        if params.attendees:
            ms_body["attendees"] = [
                {"emailAddress": {"address": em}, "type": "required"} for em in params.attendees
            ]
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    "https://graph.microsoft.com/v1.0/me/events",
                    headers={"Authorization": f"Bearer {access_token}"},
                    json=ms_body,
                )
                if resp.status_code in (200, 201):
                    data = resp.json()
                    return "microsoft_calendar", str(data.get("id", ""))
        except Exception as exc:  # noqa: BLE001
            logger.warning("microsoft_calendar_create_failed", error=str(exc))

    return None


class CalendarListArgs(BaseModel):
    days_ahead: int = Field(default=7, description="عدد الأيام القادمة للاستعلام عن المواعيد")


class CalendarListTool(BaseTool):
    """أداة استعراض الأحداث والمواعيد القادمة في التقويم (Google / Microsoft / Local) (Tier 0)."""

    name: str = "calendar_list"
    description: str = "عرض قائمة المواعيد والاجتماعات المجدولة في تقويم Google أو Microsoft أو التقويم المحلي للأيام القادمة"
    risk_tier: int = 0
    executor: str = "server"
    returns_untrusted: bool = True
    args_model: type[BaseModel] = CalendarListArgs

    async def run(self, args: BaseModel, ctx: dict[str, Any]) -> dict[str, Any]:
        params = CalendarListArgs.model_validate(args.model_dump())
        session = ctx.get("session")

        now = datetime.now(UTC)
        cutoff = (now + timedelta(days=params.days_ahead)).isoformat()
        now_iso = now.isoformat()

        async def _query(s: AsyncSession) -> tuple[list[dict[str, Any]], list[str]]:
            sources: list[str] = ["local"]
            stmt = (
                select(Event)
                .where(Event.source == "calendar")
                .where(Event.occurred_at >= now_iso)
                .where(Event.occurred_at <= cutoff)
                .order_by(Event.occurred_at.asc())
            )
            res = await s.execute(stmt)
            events = res.scalars().all()
            merged: list[dict[str, Any]] = [
                {
                    "id": ev.id,
                    "source": "local",
                    "title": wrap_untrusted(ev.content or "موعد بدون عنوان", "calendar", ev.id),
                    "start_time": ev.occurred_at,
                    "sender": ev.sender_name,
                }
                for ev in events
            ]

            g_events = await _fetch_google_calendar_events(s, now_iso, cutoff)
            if g_events:
                sources.append("google_calendar")
                merged.extend(g_events)

            ms_events = await _fetch_microsoft_calendar_events(s, now_iso, cutoff)
            if ms_events:
                sources.append("microsoft_calendar")
                merged.extend(ms_events)

            merged.sort(key=lambda x: str(x.get("start_time") or ""))
            return merged, sources

        if session:
            events_list, sources = await _query(session)
        else:
            async with async_session_factory() as sess:
                events_list, sources = await _query(sess)

        return {"events": events_list, "count": len(events_list), "sources": sources}


async def persist_calendar_event(
    session: AsyncSession,
    device_id: str,
    params: "CalendarCreateArgs",
) -> dict[str, Any]:
    """إنشاء الموعد فعلياً في التقويم السحابي (إن رُبط) والمحلي داخل قاعدة البيانات."""
    from app.db.models import Device

    cloud_res = await _create_cloud_calendar_event(session, params)
    event_id = f"cal_{secrets.token_hex(6)}"
    now_iso = datetime.now(UTC).isoformat()
    ext_id = cloud_res[1] if cloud_res else f"ext_{secrets.token_hex(6)}"
    valid_dev_id: str | None = None
    if device_id:
        dev_res = await session.execute(select(Device.id).where(Device.id == device_id))
        valid_dev_id = dev_res.scalar_one_or_none()
    event = Event(
        id=event_id,
        device_id=valid_dev_id,
        source="calendar",
        external_id=ext_id,
        thread_key=f"calendar:{event_id}",
        sender_name="المستخدم",
        content=params.title,
        reply_capable=0,
        occurred_at=params.start_time,
        received_at=now_iso,
    )
    session.add(event)
    await session.flush()
    return {
        "event_id": event.id,
        "cloud_provider": cloud_res[0] if cloud_res else "local",
        "cloud_event_id": cloud_res[1] if cloud_res else None,
        "title": params.title,
        "start_time": params.start_time,
        "end_time": params.end_time,
        "status": "created",
    }


class CalendarCreateArgs(BaseModel):
    title: str = Field(..., description="عنوان الموعد أو الاجتماع")
    start_time: str = Field(..., description="تاريخ ووقت البدء بصيغة ISO 8601")
    end_time: str = Field(..., description="تاريخ ووقت الانتهاء بصيغة ISO 8601")
    description: str | None = Field(default=None, description="تفاصيل إضافية أو رابط الاجتماع")
    attendees: list[str] = Field(default_factory=list, description="قائمة المدعوين (إيميلاتهم)")


class CalendarCreateTool(BaseTool):
    """أداة إنشاء موعد جديد في التقويم (Tier 1 إذا بلا مدعوين، Tier 3 إذا بمدعوين)."""

    name: str = "calendar_create"
    description: str = "إضافة موعد أو اجتماع جديد في التقويم (يتزامن تلقائياً مع Google/Microsoft عند الربط، ويتطلب اعتماداً عند وجود مدعوين)"
    risk_tier: int = 1
    executor: str = "server"
    returns_untrusted: bool = False
    args_model: type[BaseModel] = CalendarCreateArgs

    async def run(self, args: BaseModel, ctx: dict[str, Any]) -> dict[str, Any]:
        params = CalendarCreateArgs.model_validate(args.model_dump())
        device_id = ctx.get("device_id", "")
        session = ctx.get("session")

        # إذا وُجد مدعوون، يُعد إجراءً عالي الخطورة Tier 3 ويتطلب اعتماداً بشرياً صريحاً مع البصمة
        if params.attendees and len(params.attendees) > 0:
            elevated = int(ctx.get("elevated_tier") or 0)
            target_tier = max(3, elevated)

            async def _create_hitl(s: AsyncSession) -> dict[str, Any]:
                action = await HITLEngine.create_action(
                    session=s,
                    device_id=device_id,
                    tool=self,
                    args_dict=params.model_dump(),
                    session_tainted=True,
                    recipient_info={"attendees": params.attendees},
                    extra_warnings=[f"إرسال دعوات خارجية إلى {len(params.attendees)} مدعو"],
                    risk_tier_override=target_tier,
                )
                return {
                    "action_id": action.id,
                    "status": "PENDING_APPROVAL",
                    "risk_tier": action.risk_tier,
                    "requires_biometric": True,
                    "preview": f"إنشاء موعد '{params.title}' ودعوة {len(params.attendees)} مدعو",
                }

            if session:
                return await _create_hitl(session)
            async with async_session_factory() as sess:
                res = await _create_hitl(sess)
                await sess.commit()
                return res

        # بلا مدعوين: يُنشأ الموعد مباشرة في التقويم السحابي (إن رُبط) والمحلي (Tier 1)
        if session:
            return await persist_calendar_event(session, device_id, params)
        async with async_session_factory() as sess:
            res = await persist_calendar_event(sess, device_id, params)
            await sess.commit()
            return res
