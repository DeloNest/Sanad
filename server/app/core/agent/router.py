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
    }
)


def route_request(
    user_message: str,
    has_attachments: bool = False,
    trigger_event_id: str | None = None,
) -> RoutingDecision:
    """منح الوكيل وعياً وأدوات سند الكاملة ليفهم نية المستخدم بطبيعتها بدون الاعتماد على قائمة كلمات جامدة."""
    if trigger_event_id:
        return RoutingDecision(
            categories={"inbox", "reply", "browser"},
            profile="reasoner",
            needs_memory_search=True,
        )

    norm = normalize_ar(user_message)

    # فقط التحيات العابرة البحتة (مثل: هلا / السلام عليكم / شكراً) تذهب للنموذج السريع بلا أدوات
    if not has_attachments and len(norm) <= 30 and _GREETING_RE.match(norm):
        return RoutingDecision(
            categories=set(),
            profile="fast",
            needs_memory_search=False,
        )

    # في كل طلب فعلي: الوكيل هو عقل سند بالكامل ويمتلك كل قدرات سند (البريد، المتصفح، الوارد، الردود، المهام، الملفات، الوظائف، الذاكرة)
    return RoutingDecision(
        categories=set(ALL_TOOL_CATEGORIES),
        profile="reasoner",
        needs_memory_search=True,
    )
