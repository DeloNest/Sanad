"""محلل الجدولة باللغة الطبيعية (العربية والإنجليزية) لتحويل العبارات إلى أوقات ISO-8601."""

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from app.config import settings


@dataclass(frozen=True)
class ParsedSchedule:
    run_at_iso: str
    recurrence: str | None  # None | daily | weekly:<weekday>
    summary_ar: str


_AR_WEEKDAYS: dict[str, int] = {
    "الاثنين": 0,
    "الإثنين": 0,
    "اثنين": 0,
    "إثنين": 0,
    "الثلاثاء": 1,
    "ثلاثاء": 1,
    "الأربعاء": 2,
    "الاربعاء": 2,
    "أربعاء": 2,
    "اربعاء": 2,
    "الخميس": 3,
    "خميس": 3,
    "الجمعة": 4,
    "الجمعه": 4,
    "جمعة": 4,
    "جمعه": 4,
    "السبت": 5,
    "سبت": 5,
    "الأحد": 6,
    "الاحد": 6,
    "أحد": 6,
    "احد": 6,
}


def parse_natural_schedule(text: str, now_utc: datetime | None = None) -> ParsedSchedule:
    """تحويل نص عربي أو إنجليزي طبيعي إلى موعد تنفيذي دقيق بالمنطقة الزمنية للمستخدم."""
    tz = ZoneInfo(settings.timezone)
    base_utc = now_utc or datetime.now(UTC)
    local_now = base_utc.astimezone(tz)
    raw = text.strip()
    low = raw.lower()

    # 1. "بعد X دقيقة / ساعة"
    m_min = re.search(r"بعد\s+(\d+)\s*(?:دقيقة|دقيقه|دقائق|د)", raw)
    if m_min:
        mins = max(1, int(m_min.group(1)))
        target = local_now + timedelta(minutes=mins)
        return ParsedSchedule(
            run_at_iso=target.astimezone(UTC).isoformat(),
            recurrence=None,
            summary_ar=f"بعد {mins} دقيقة ({target.strftime('%H:%M')})",
        )

    m_hr = re.search(r"بعد\s+(\d+)\s*(?:ساعة|ساعه|ساعات)", raw)
    if m_hr:
        hrs = max(1, int(m_hr.group(1)))
        target = local_now + timedelta(hours=hrs)
        return ParsedSchedule(
            run_at_iso=target.astimezone(UTC).isoformat(),
            recurrence=None,
            summary_ar=f"بعد {hrs} ساعة ({target.strftime('%H:%M')})",
        )

    if "بعد ساعة" in raw or "بعد ساعه" in raw or "in 1 hour" in low:
        target = local_now + timedelta(hours=1)
        return ParsedSchedule(
            run_at_iso=target.astimezone(UTC).isoformat(),
            recurrence=None,
            summary_ar=f"بعد ساعة ({target.strftime('%H:%M')})",
        )

    # استخراج الساعة إن وُجدت (مثل "الساعة 9 صباحاً" أو "10:30 مساءً" أو "09:00")
    hour, minute = 9, 0
    m_time = re.search(
        r"(?:الساعة|الساعه|at)?\s*(\d{1,2})(?::(\d{2}))?\s*(صباحاً|صباحا|مساءً|مساءا|مساء|am|pm)?",
        raw,
        re.IGNORECASE,
    )
    if m_time and m_time.group(1):
        h = int(m_time.group(1))
        mn = int(m_time.group(2) or 0)
        ampm = (m_time.group(3) or "").lower()
        if ampm in ("مساءً", "مساءا", "مساء", "pm") and h < 12:
            h += 12
        elif ampm in ("صباحاً", "صباحا", "am") and h == 12:
            h = 0
        if 0 <= h <= 23 and 0 <= mn <= 59:
            hour, minute = h, mn

    # 2. "كل يوم" / "daily"
    if "كل يوم" in raw or "يومياً" in raw or "يوميا" in raw or "daily" in low:
        target = local_now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if target <= local_now:
            target += timedelta(days=1)
        return ParsedSchedule(
            run_at_iso=target.astimezone(UTC).isoformat(),
            recurrence="daily",
            summary_ar=f"يومياً الساعة {target.strftime('%H:%M')}",
        )

    # 3. "كل <يوم أسبوع>"
    for day_ar, wd in _AR_WEEKDAYS.items():
        if f"كل {day_ar}" in raw:
            days_ahead = (wd - local_now.weekday()) % 7
            target = (local_now + timedelta(days=days_ahead)).replace(
                hour=hour, minute=minute, second=0, microsecond=0
            )
            if target <= local_now:
                target += timedelta(days=7)
            return ParsedSchedule(
                run_at_iso=target.astimezone(UTC).isoformat(),
                recurrence=f"weekly:{wd}",
                summary_ar=f"كل {day_ar} الساعة {target.strftime('%H:%M')}",
            )

    # 4. "بكرة" / "غداً" / "tomorrow"
    if "بكرة" in raw or "بكره" in raw or "غداً" in raw or "غدا" in raw or "tomorrow" in low:
        target = (local_now + timedelta(days=1)).replace(
            hour=hour, minute=minute, second=0, microsecond=0
        )
        return ParsedSchedule(
            run_at_iso=target.astimezone(UTC).isoformat(),
            recurrence=None,
            summary_ar=f"غداً الساعة {target.strftime('%H:%M')}",
        )

    # الافتراضي: اليوم في الساعة المحددة (أو غداً إن مضت)
    target = local_now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= local_now:
        target += timedelta(days=1)
    return ParsedSchedule(
        run_at_iso=target.astimezone(UTC).isoformat(),
        recurrence=None,
        summary_ar=f"{target.strftime('%Y-%m-%d %H:%M')}",
    )
