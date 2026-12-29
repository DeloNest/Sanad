"""موجّه النية السريع واختيار الأدوات عند الحاجة (Lazy Tool Router).

يقلص حمل الـ Tokens من ~3,363 token (20 أداة) إلى 0–800 token (0–4 أدوات) حسب نية المستخدم،
ويحدد متى يمكن استخدام النموذج السريع (fast) بدلاً من النموذج الثقيل (reasoner).
"""

import re
from dataclasses import dataclass

from app.core.text.normalize_ar import normalize_ar


@dataclass(frozen=True)
class RoutingDecision:
    """نتيجة توجيه الطلب قبل استدعاء النموذج."""

    categories: set[str]
    profile: str  # "fast" | "reasoner"
    needs_memory_search: bool


# تحيات وأسئلة خفيفة لا تحتاج أدوات ولا بحث ذاكرة
_GREETING_RE = re.compile(
    r"^(مرحبا|اهلا|هلا|السلام عليكم|صباح الخير|مساء الخير|كيف حالك|شخبارك|وش اخبارك|"
    r"شكرا|مشكور|يعطيك العافيه|تسلم|تمام|طيب|اوكي|ok|hi|hello|hey|thanks|thank you)[\s!.؟?]*$",
    re.IGNORECASE,
)

_CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "inbox": (
        "رساله",
        "رسائل",
        "واتساب",
        "واتس",
        "اشعار",
        "اشعارات",
        "تنبيه",
        "تنبيهات",
        "مكالمه",
        "مكالمات",
        "اتصال",
        "فائته",
        "نصيه",
        "sms",
        "whatsapp",
        "telegram",
        "تيليجرام",
        "تلقرام",
        "مين كلمني",
        "مين راسلني",
        "وش وصلني",
        "وش جاني",
        "احدث",
        "اخر رساله",
        "اخر اشعار",
        "صندوق الوارد",
        "محادثه",
        "ابحث في",
    ),
    "reply": (
        "رد على",
        "رد علي",
        "رد ل",
        "ردله",
        "ردلها",
        "ردلهم",
        "ارسل",
        "ارسال",
        "جاوب",
        "مسوده",
        "اكتب رد",
        "قل له",
        "قله",
        "reply",
        "send",
    ),
    "briefing": (
        "وش صار",
        "ايش صار",
        "ايجاز",
        "ملخص اليوم",
        "ملخص الصباح",
        "ملخص المساء",
        "briefing",
        "تقرير اليوم",
    ),
    "memory": (
        "تذكر",
        "احفظ",
        "لا تنسى",
        "تفضيل",
        "تفضيلاتي",
        "اسلوبي",
        "وش تعرف عني",
        "ذاكره",
        "الذاكره",
        "remember",
        "memory",
    ),
    "reminders": (
        "ذكرني",
        "تذكير",
        "تذكيرات",
        "مهمه",
        "مهام",
        "جدول",
        "جدوله",
        "بكره",
        "غدا",
        "الساعه",
        "بعد ساعه",
        "todo",
        "remind",
        "schedule",
    ),
    "documents": (
        "ملف",
        "مستند",
        "مرفق",
        "وورد",
        "اكسل",
        "بوربوينت",
        "تقرير",
        "جدول بيانات",
        "عرض تقديمي",
        "docx",
        "xlsx",
        "pptx",
        "pdf",
        "word",
        "excel",
        "powerpoint",
        "لخص",
    ),
    "calendar": (
        "تقويم",
        "موعد",
        "مواعيد",
        "اجتماع",
        "اجتماعات",
        "calendar",
        "meeting",
        "event",
    ),
    "email": (
        "ايميل",
        "ايميلات",
        "بريد",
        "جيميل",
        "اوتلوك",
        "email",
        "gmail",
        "outlook",
        "mail",
        "inbox",
        "الوارد",
    ),
    "browser": (
        "متصفح",
        "موقع",
        "افتح",
        "تصفح",
        "واتساب ويب",
        "واتس ويب",
        "تيليجرام ويب",
        "لينكد",
        "لينكدان",
        "linkedin",
        "قوقل",
        "جوجل",
        "google",
        "مايكروسوفت",
        "microsoft",
        "ادوبي",
        "adobe",
        "نوشن",
        "notion",
        "قيتهاب",
        "github",
        "حساب",
        "حسابي",
        "حسابات",
        "حساباتي",
        "درايف",
        "drive",
        "browser",
        "whatsapp web",
        "telegram web",
        "http://",
        "https://",
    ),
    "jobs": (
        "وظيفه",
        "وظايف",
        "وظائف",
        "توظيف",
        "سيره",
        "سيرتي",
        "الذاتيه",
        "قدم لي",
        "تقديم",
        "جدارات",
        "تمهير",
        "لينكد",
        "لينكدان",
        "linkedin",
        "job",
        "jobs",
        "career",
        "cv",
        "resume",
        "اخبار الوظايف",
        "اخبار الوظائف",
    ),
    "mcp": (
        "mcp",
        "notion",
        "نوشن",
        "github",
        "قيتهاب",
        "obsidian",
        "اوبسيديان",
        "home assistant",
        "اضافه",
        "اداه خارجيه",
        "خادم",
    ),
}


ALL_TOOL_CATEGORIES: frozenset[str] = frozenset(
    {
        "inbox",
        "reply",
        "briefing",
        "memory",
        "reminders",
        "documents",
        "calendar",
        "email",
        "browser",
        "jobs",
        "mcp",
    }
)


_NORMALIZED_CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    cat: tuple(normalize_ar(kw) for kw in kws if normalize_ar(kw))
    for cat, kws in _CATEGORY_KEYWORDS.items()
}


def route_request(
    user_message: str,
    has_attachments: bool = False,
    trigger_event_id: str | None = None,
) -> RoutingDecision:
    """توجيه ذكي وهجين لاختيار فئات الأدوات المطلوبة فقط (تقليص استهلاك الـ Tokens مع أمان التراجع الكامل)."""
    if trigger_event_id:
        return RoutingDecision(
            categories={"inbox", "reply", "browser"},
            profile="reasoner",
            needs_memory_search=True,
        )

    norm = normalize_ar(user_message)

    # 1. التحيات العابرة البحتة تذهب للنموذج السريع بلا أدوات ولا بحث ذاكرة
    if not has_attachments and len(norm) <= 30 and _GREETING_RE.match(norm):
        return RoutingDecision(
            categories=set(),
            profile="fast",
            needs_memory_search=False,
        )

    # 2. مطابقة ذكية لفئات الأدوات مع ربط المجالات المتكاملة
    matched: set[str] = set()
    for category, keywords in _NORMALIZED_CATEGORY_KEYWORDS.items():
        if any(kw in norm for kw in keywords):
            matched.add(category)

    if has_attachments:
        matched.update({"documents", "memory"})

    # 3. تراجع آمن إلى كافة الأدوات للطلبات العامة أو الغامضة غير المطابقة لكلمات مفتاحية
    if not matched:
        return RoutingDecision(
            categories=set(ALL_TOOL_CATEGORIES),
            profile="reasoner",
            needs_memory_search=True,
        )

    # 4. ربط المجالات المتكاملة (Domain Coupling) حتى لا تُحرم المهمة من أداة مكملة
    if "inbox" in matched:
        matched.update({"reply", "browser"})
    if "reply" in matched:
        matched.update({"inbox", "browser"})
    if "email" in matched:
        matched.add("browser")
    if "jobs" in matched:
        matched.update({"browser", "documents"})
    if "briefing" in matched:
        matched.update({"inbox", "calendar"})

    return RoutingDecision(
        categories=matched,
        profile="reasoner",
        needs_memory_search=True,
    )
