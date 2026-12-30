"""واجهة صيّاد الوظائف والسيرة الذاتية ومصادر أخبار الوظائف (/v1/jobs)."""

import html
import io
import json
import re
import uuid
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from typing import Any, Literal
from urllib.parse import quote_plus

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.security import require_web_auth
from app.db.base import get_db_session
from app.db.models import Setting

router = APIRouter(prefix="/v1/jobs", tags=["jobs"])

CV_PROFILE_KEY = "sanad_cv_profile_v3"
SAVED_JOBS_KEY = "sanad_saved_jobs_v3"
JOB_NEWS_PREFS_KEY = "sanad_job_news_prefs_v1"

JOB_NEWS_FEEDS: list[dict[str, str]] = [
    {
        "source": "إعلانات الوظائف السعودية (Google News)",
        "url": (
            "https://news.google.com/rss/search?q="
            + quote_plus('"وظائف شاغرة" OR "تعلن عن وظائف" OR جدارات OR تمهير السعودية')
            + "&hl=ar&gl=SA&ceid=SA:ar"
        ),
    },
    {
        "source": "وظائف التقنية والبرمجة (Google News)",
        "url": (
            "https://news.google.com/rss/search?q="
            + quote_plus('("وظائف تقنية" OR "وظائف برمجة" OR "مطور" OR "مهندس") توظيف السعودية')
            + "&hl=ar&gl=SA&ceid=SA:ar"
        ),
    },
]

_POSITIVE_JOB_KEYWORDS = (
    "وظائف",
    "وظيفة",
    "توظيف",
    "شاغرة",
    "شواغر",
    "تقديم",
    "جدارات",
    "تمهير",
    "هدف",
    "طرح وظائف",
    "تعلن عن وظائف",
    "تعلن فتح التقديم",
    "برنامج تدريبي",
    "برامج تدريبية",
    "خريجين",
    "حديثي التخرج",
    "حملة البكالوريوس",
    "مقابلة عمل",
    "مقابلات وظيفية",
    "سوق العمل",
    "فرص عمل",
    "فرصة عمل",
    "وظائف عسكرية",
    "وظائف حكومية",
    "وظائف إدارية",
    "وظائف تقنية",
    "تعاقد",
    "رواتب",
    "career",
    "careers",
    "hiring",
    "vacancy",
    "vacancies",
    "recruitment",
    "internship",
    "graduate program",
    "job opening",
    "jobs",
)

_STRONG_JOB_OVERRIDE = ("وظائف شاغرة", "تعلن عن وظائف", "فتح التقديم", "توظيف", "جدارات", "تمهير")

_NEGATIVE_NOISE_KEYWORDS = (
    "مباراة",
    "الدوري",
    "الهلال",
    "النصر",
    "الاتحاد",
    "الأهلي",
    "كرة القدم",
    "أغنية",
    "فيلم",
    "مسلسل",
    "الطقس",
    "أمطار",
    "زلزال",
    "حوادث",
    "حادث مروري",
    "جريمة",
    "قتل",
    "توقعات الأبراج",
    "حظك اليوم",
    "مهرجان",
    "حفل غنائي",
    "ترتيب الفرق",
    "كأس العالم",
    "أهداف المباراة",
)

_KNOWN_SKILLS: list[str] = [
    "Python",
    "FastAPI",
    "Django",
    "Flask",
    "JavaScript",
    "TypeScript",
    "React",
    "Next.js",
    "Vue",
    "Angular",
    "Node.js",
    "Kotlin",
    "Java",
    "Swift",
    "Flutter",
    "Dart",
    "C#",
    ".NET",
    "C++",
    "Go",
    "Rust",
    "PHP",
    "Laravel",
    "SQL",
    "PostgreSQL",
    "MySQL",
    "MongoDB",
    "Redis",
    "Docker",
    "Kubernetes",
    "Linux",
    "Git",
    "GitHub",
    "CI/CD",
    "AWS",
    "Azure",
    "GCP",
    "REST API",
    "GraphQL",
    "Microservices",
    "Machine Learning",
    "AI",
    "LLM",
    "PyTorch",
    "TensorFlow",
    "Data Analysis",
    "Power BI",
    "Excel",
    "Figma",
    "UI/UX",
    "Tailwind",
    "HTML",
    "CSS",
    "DevOps",
    "Cybersecurity",
    "Network Security",
    "Agile",
    "Scrum",
    "Project Management",
    "Product Management",
    "Jira",
    "تحليل البيانات",
    "إدارة المشاريع",
    "أمن المعلومات",
    "تصميم واجهات",
    "تطوير التطبيقات",
    "هندسة البرمجيات",
]

_KNOWN_TITLE_KEYWORDS: list[str] = [
    "Software Engineer",
    "Senior Software Engineer",
    "Backend Developer",
    "Frontend Developer",
    "Full Stack Developer",
    "Mobile Developer",
    "Android Developer",
    "iOS Developer",
    "Data Analyst",
    "Data Scientist",
    "AI Engineer",
    "ML Engineer",
    "DevOps Engineer",
    "Cloud Engineer",
    "Cybersecurity Engineer",
    "Product Manager",
    "Project Manager",
    "UI/UX Designer",
    "QA Engineer",
    "System Administrator",
    "IT Support",
    "مهندس برمجيات",
    "مطور برمجيات",
    "مطور تطبيقات",
    "مطور ويب",
    "محلل بيانات",
    "مهندس ذكاء اصطناعي",
    "مدير مشاريع",
    "مدير منتج",
    "أخصائي أمن سيبراني",
    "مصمم واجهات",
    "دعم فني",
]


def is_job_relevant(title: str, source: str = "") -> bool:
    """تصفية صارمة لأخبار الوظائف لرفض الأخبار الرياضية أو الفنية أو غير ذات الصلة."""
    combined = f"{title} {source}".lower()
    if not combined.strip():
        return False
    has_strong = any(k in combined for k in _STRONG_JOB_OVERRIDE)
    if not has_strong and any(noise in combined for noise in _NEGATIVE_NOISE_KEYWORDS):
        return False
    return any(pos in combined for pos in _POSITIVE_JOB_KEYWORDS)


class CvProfilePayload(BaseModel):
    full_name: str = Field(default="", max_length=120)
    target_titles: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    locations: list[str] = Field(default_factory=lambda: ["الرياض", "جدة", "عن بُعد"])
    experience_years: int = Field(default=0, ge=0, le=50)
    cv_text: str = Field(default="", max_length=25000)
    email: str = Field(default="", max_length=160)
    phone: str = Field(default="", max_length=60)
    summary: str = Field(default="", max_length=3000)
    experience: list[str] = Field(default_factory=list)
    education: list[str] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)
    source_filename: str = Field(default="", max_length=200)


class JobSearchRequest(BaseModel):
    query: str = Field(default="", max_length=200)
    location: str = Field(default="", max_length=100)
    use_cv: bool = True
    limit: int = Field(default=12, ge=1, le=30)


class SaveJobRequest(BaseModel):
    title: str
    company: str = ""
    source: str = ""
    url: str = ""
    location: str = ""
    match_score: int = 0
    status: str = "saved"  # saved | applying | applied | rejected
    notes: str = ""


class ToggleFavoriteNewsRequest(BaseModel):
    title: str = Field(..., max_length=400)
    source: str = Field(default="", max_length=160)
    url: str = Field(..., max_length=1200)
    published_at: str = Field(default="", max_length=120)


class NewsSourceActionRequest(BaseModel):
    source: str = Field(..., min_length=1, max_length=160)
    action: Literal["favorite", "unfavorite", "hide", "unhide"]


def _empty_cv_profile() -> dict[str, Any]:
    return {
        "full_name": "",
        "target_titles": [],
        "skills": [],
        "locations": ["الرياض", "جدة", "عن بُعد"],
        "experience_years": 0,
        "cv_text": "",
        "email": "",
        "phone": "",
        "summary": "",
        "experience": [],
        "education": [],
        "certifications": [],
        "languages": [],
        "source_filename": "",
    }


def _empty_news_prefs() -> dict[str, Any]:
    return {
        "favorite_news": [],
        "favorite_sources": [],
        "hidden_sources": [],
    }


async def load_cv_profile(session: AsyncSession) -> dict[str, Any]:
    base = _empty_cv_profile()
    row = await session.scalar(select(Setting).where(Setting.key == CV_PROFILE_KEY))
    if not row or not row.value_json:
        return base
    try:
        parsed = json.loads(row.value_json)
        if isinstance(parsed, dict):
            return {**base, **parsed}
    except Exception:  # noqa: BLE001
        pass
    return base


async def save_cv_profile(session: AsyncSession, profile: dict[str, Any]) -> None:
    now = datetime.now(UTC).isoformat()
    raw = json.dumps(profile, ensure_ascii=False)
    row = await session.scalar(select(Setting).where(Setting.key == CV_PROFILE_KEY))
    if row:
        row.value_json = raw
        row.updated_at = now
    else:
        session.add(Setting(key=CV_PROFILE_KEY, value_json=raw, updated_at=now))
    await session.flush()


async def load_saved_jobs(session: AsyncSession) -> list[dict[str, Any]]:
    row = await session.scalar(select(Setting).where(Setting.key == SAVED_JOBS_KEY))
    if not row or not row.value_json:
        return []
    try:
        data = json.loads(row.value_json)
        return data if isinstance(data, list) else []
    except Exception:  # noqa: BLE001
        return []


async def save_saved_jobs(session: AsyncSession, jobs: list[dict[str, Any]]) -> None:
    now = datetime.now(UTC).isoformat()
    raw = json.dumps(jobs, ensure_ascii=False)
    row = await session.scalar(select(Setting).where(Setting.key == SAVED_JOBS_KEY))
    if row:
        row.value_json = raw
        row.updated_at = now
    else:
        session.add(Setting(key=SAVED_JOBS_KEY, value_json=raw, updated_at=now))
    await session.flush()


async def load_news_prefs(session: AsyncSession) -> dict[str, Any]:
    base = _empty_news_prefs()
    row = await session.scalar(select(Setting).where(Setting.key == JOB_NEWS_PREFS_KEY))
    if not row or not row.value_json:
        return base
    try:
        parsed = json.loads(row.value_json)
        if isinstance(parsed, dict):
            return {
                "favorite_news": list(parsed.get("favorite_news") or []),
                "favorite_sources": list(parsed.get("favorite_sources") or []),
                "hidden_sources": list(parsed.get("hidden_sources") or []),
            }
    except Exception:  # noqa: BLE001
        pass
    return base


async def save_news_prefs(session: AsyncSession, prefs: dict[str, Any]) -> None:
    now = datetime.now(UTC).isoformat()
    raw = json.dumps(prefs, ensure_ascii=False)
    row = await session.scalar(select(Setting).where(Setting.key == JOB_NEWS_PREFS_KEY))
    if row:
        row.value_json = raw
        row.updated_at = now
    else:
        session.add(Setting(key=JOB_NEWS_PREFS_KEY, value_json=raw, updated_at=now))
    await session.flush()


def _detect_section(line: str) -> str | None:
    clean = re.sub(r"[:\-–—•·]+$", "", line).strip().lower()
    if len(clean) > 40:
        return None
    mappings = {
        "summary": (
            "summary",
            "profile",
            "objective",
            "about me",
            "about",
            "ملخص",
            "نبذة",
            "الهدف الوظيفي",
            "الملخص المهني",
        ),
        "experience": (
            "experience",
            "work experience",
            "employment",
            "career history",
            "work history",
            "الخبرات",
            "الخبرات العملية",
            "الخبرة العملية",
            "المسار المهني",
        ),
        "education": ("education", "academic", "التعليم", "المؤهلات", "المؤهل العلمي", "الدراسة"),
        "skills": (
            "skills",
            "technical skills",
            "core competencies",
            "technologies",
            "المهارات",
            "المهارات التقنية",
            "الكفاءات",
        ),
        "certifications": (
            "certifications",
            "certificates",
            "courses",
            "licenses",
            "الشهادات",
            "الدورات",
            "الشهادات والدورات",
        ),
        "languages": ("languages", "اللغات"),
    }
    for sec, headers in mappings.items():
        if clean in headers:
            return sec
    return None


def parse_cv_text(raw_text: str) -> dict[str, Any]:
    """استخلاص منظم وحتمي (عربي + إنجليزي) لمعلومات السيرة الذاتية من نص PDF أو TXT."""
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n").strip()
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in text.split("\n")]
    lines = [ln for ln in lines if ln]

    email_m = re.search(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", text)
    email = email_m.group(0) if email_m else ""

    phone_m = re.search(r"(?:\+?966|05|\+\d{1,3})[\s\-]?(?:\d[\s\-]?){7,11}\d", text)
    phone = re.sub(r"\s+", " ", phone_m.group(0)).strip() if phone_m else ""

    # الاسم: أول سطر قصير ونظيف لا يحتوي على إيميل أو رابط أو عنوان قسم
    full_name = ""
    for ln in lines[:6]:
        if (
            "@" in ln
            or "http" in ln.lower()
            or re.search(r"\d{4,}", ln)
            or _detect_section(ln) is not None
        ):
            continue
        if 2 <= len(ln) <= 60:
            full_name = re.sub(r"^[•\-–—|]+\s*", "", ln).strip()
            break

    # تجميع الأقسام
    buckets: dict[str, list[str]] = {
        "summary": [],
        "experience": [],
        "education": [],
        "skills": [],
        "certifications": [],
        "languages": [],
    }
    current_sec: str | None = None
    for ln in lines:
        detected = _detect_section(ln)
        if detected:
            current_sec = detected
            continue
        if current_sec and ln != full_name:
            buckets[current_sec].append(re.sub(r"^[•\-–—*·▪]\s*", "", ln).strip())

    # المهارات (من قاموس المهارات + قسم المهارات)
    found_skills: list[str] = []
    lower_text = text.lower()
    for sk in _KNOWN_SKILLS:
        pat = re.escape(sk.lower())
        if len(sk) <= 3 and sk.isascii():
            if re.search(rf"(?<![a-z0-9]){pat}(?![a-z0-9])", lower_text):
                found_skills.append(sk)
        elif sk.lower() in lower_text:
            found_skills.append(sk)
    for ln in buckets["skills"]:
        for part in re.split(r"[,،|•/;]+", ln):
            cleaned = part.strip()
            if 2 <= len(cleaned) <= 36 and cleaned.lower() not in {s.lower() for s in found_skills}:
                found_skills.append(cleaned)

    # المسميات المستهدفة
    found_titles: list[str] = []
    scan_title_zone = "\n".join(lines[:10] + buckets["experience"][:8]).lower()
    for t in _KNOWN_TITLE_KEYWORDS:
        if t.lower() in scan_title_zone and t not in found_titles:
            found_titles.append(t)

    # سنوات الخبرة
    exp_years = 0
    yr_m = re.search(r"(\d{1,2})\s*\+?\s*(?:years?|yrs?|سنوات|سنة|أعوام|عام)", lower_text)
    if yr_m:
        exp_years = min(40, int(yr_m.group(1)))
    else:
        exp_text = " ".join(buckets["experience"])
        years_found = [int(y) for y in re.findall(r"\b(20[0-2]\d|199\d)\b", exp_text)]
        if years_found:
            cur_yr = datetime.now(UTC).year
            latest = (
                cur_yr
                if ("present" in exp_text.lower() or "حتى الآن" in exp_text)
                else max(years_found)
            )
            exp_years = max(0, min(40, latest - min(years_found)))

    # اللغات
    languages: list[str] = []
    for lang_label, tokens in (
        ("العربية", ("arabic", "العربية", "عربي")),
        ("English", ("english", "الإنجليزية", "انجليزي")),
        ("Français", ("french", "الفرنسية")),
    ):
        if any(tok in lower_text for tok in tokens):
            languages.append(lang_label)
    if not languages and buckets["languages"]:
        languages = buckets["languages"][:4]

    summary = " ".join(buckets["summary"][:6])[:1200]
    experience = [x[:240] for x in buckets["experience"] if len(x) >= 6][:10]
    education = [x[:200] for x in buckets["education"] if len(x) >= 5][:5]
    certifications = [x[:180] for x in buckets["certifications"] if len(x) >= 4][:8]

    return {
        "full_name": full_name,
        "email": email,
        "phone": phone,
        "experience_years": exp_years,
        "target_titles": found_titles[:6],
        "skills": list(dict.fromkeys(found_skills))[:24],
        "summary": summary,
        "experience": experience,
        "education": education,
        "certifications": certifications,
        "languages": languages,
        "cv_text": text[:25000],
    }


def score_job_against_cv(title: str, snippet: str, cv: dict[str, Any]) -> tuple[int, list[str]]:
    """حساب نسبة التطابق التقريبية (0..100) مع السيرة الذاتية واستخراج الكلمات المتطابقة."""
    haystack = f"{title} {snippet}".lower()
    keywords: list[str] = []
    for k in (cv.get("target_titles") or []) + (cv.get("skills") or []):
        tok = str(k).strip().lower()
        if len(tok) >= 2:
            keywords.append(tok)
    if not keywords:
        return 50, []
    matched = [k for k in dict.fromkeys(keywords) if k in haystack]
    ratio = len(matched) / max(min(len(keywords), 6), 1)
    score = min(98, max(20, int(25 + ratio * 73)))
    return score, matched[:6]


async def search_live_jobs_and_news(
    query: str,
    location: str,
    cv: dict[str, Any],
    limit: int = 12,
    news_only: bool = False,
) -> list[dict[str, Any]]:
    """جلب وظائف وأخبار وظائف حقيقية من LinkedIn العام وGoogle News RSS بمصادر موثّقة وتصفية صارمة."""
    eff_query = query.strip()
    if not eff_query and cv.get("target_titles"):
        eff_query = " ".join(cv["target_titles"][:2])
    if not eff_query:
        eff_query = "وظائف تقنية" if news_only else "Software Engineer"
    cv_locs = cv.get("locations") or []
    eff_loc = location.strip() or (str(cv_locs[0]) if cv_locs else "Saudi Arabia")

    items: list[dict[str, Any]] = []
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "ar-SA,ar;q=0.9,en;q=0.8",
    }

    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True, headers=headers) as client:
        # 1. البحث الحي في LinkedIn Guest Jobs API العام
        if not news_only:
            try:
                li_url = (
                    "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
                    f"?keywords={quote_plus(eff_query)}&location={quote_plus(eff_loc)}&start=0"
                )
                r = await client.get(li_url)
                if r.status_code == 200 and r.text:
                    cards = re.findall(r"<li[^>]*>(.*?)</li>", r.text, flags=re.S)
                    for card in cards[:limit]:
                        title_m = re.search(
                            r'class="base-search-card__title[^"]*"[^>]*>(.*?)</h3>', card, re.S
                        )
                        comp_m = re.search(
                            r'class="base-search-card__subtitle[^"]*"[^>]*>.*?<a[^>]*>(.*?)</a>',
                            card,
                            re.S,
                        )
                        loc_m = re.search(
                            r'class="job-search-card__location[^"]*"[^>]*>(.*?)</span>', card, re.S
                        )
                        href_m = re.search(
                            r'href="(https://[^"]*linkedin\.com/jobs/view/[^"]+)"', card
                        )
                        if not title_m:
                            continue
                        title = html.unescape(re.sub(r"<[^>]+>", "", title_m.group(1))).strip()
                        company = (
                            html.unescape(re.sub(r"<[^>]+>", "", comp_m.group(1))).strip()
                            if comp_m
                            else ""
                        )
                        loc = (
                            html.unescape(re.sub(r"<[^>]+>", "", loc_m.group(1))).strip()
                            if loc_m
                            else eff_loc
                        )
                        url = href_m.group(1).split("?")[0] if href_m else ""
                        score, matched = score_job_against_cv(title, f"{company} {loc}", cv)
                        items.append(
                            {
                                "title": title,
                                "company": company,
                                "location": loc,
                                "source": "LinkedIn",
                                "url": url,
                                "match_score": score,
                                "matched_skills": matched,
                                "published_at": "",
                                "kind": "job",
                            }
                        )
            except Exception:  # noqa: BLE001
                pass

        # 2. جلب أخبار وفرص الوظائف من خلاصات RSS الرسمية مع تصفية صارمة ضد الأخبار غير المتعلقة بالوظائف
        rss_queries = (
            [
                f"https://news.google.com/rss/search?q={quote_plus(eff_query + ' وظائف شاغرة')}&hl=ar&gl=SA&ceid=SA:ar"
            ]
            if not news_only
            else [f["url"] for f in JOB_NEWS_FEEDS]
            + [
                f"https://news.google.com/rss/search?q={quote_plus(eff_query + ' توظيف')}&hl=ar&gl=SA&ceid=SA:ar"
            ]
        )
        seen_urls: set[str] = {it["url"] for it in items if it.get("url")}
        for rss_url in rss_queries[:3]:
            try:
                r = await client.get(rss_url)
                if r.status_code != 200:
                    continue
                root = ET.fromstring(r.text)
                for node in root.findall(".//item")[:14]:
                    title = (node.findtext("title") or "").strip()
                    link = (node.findtext("link") or "").strip()
                    pub = (node.findtext("pubDate") or "").strip()
                    src_node = node.find("source")
                    source_name = (
                        (src_node.text or "أخبار الوظائف").strip()
                        if src_node is not None
                        else "أخبار الوظائف"
                    )
                    # إزالة لاحقة اسم المصدر المكرر في نهاية عنوان Google News
                    if source_name and title.endswith(f" - {source_name}"):
                        title = title[: -(len(source_name) + 3)].strip()
                    if not title or link in seen_urls:
                        continue
                    if news_only and not is_job_relevant(title, source_name):
                        continue
                    seen_urls.add(link)
                    score, matched = score_job_against_cv(title, source_name, cv)
                    items.append(
                        {
                            "title": title,
                            "company": source_name,
                            "location": eff_loc,
                            "source": source_name,
                            "url": link,
                            "match_score": score,
                            "matched_skills": matched,
                            "published_at": pub,
                            "kind": "news" if news_only else "listing",
                        }
                    )
            except Exception:  # noqa: BLE001
                continue

    items.sort(key=lambda x: x.get("match_score", 0), reverse=True)
    return items[:limit]


@router.get("/profile")
async def get_cv_profile(
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    return await load_cv_profile(session)


@router.put("/profile")
async def update_cv_profile(
    req: CvProfilePayload,
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    data = req.model_dump()
    await save_cv_profile(session, data)
    await session.commit()
    return {"ok": True, "profile": data}


@router.post("/profile/import-cv")
async def import_cv_file(
    file: UploadFile = File(...),
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    """استيراد وتحليل السيرة الذاتية تلقائياً من ملف PDF أو TXT أو MD."""
    filename = (file.filename or "cv.pdf").strip()
    lower_name = filename.lower()
    if not (
        lower_name.endswith(".pdf") or lower_name.endswith(".txt") or lower_name.endswith(".md")
    ):
        raise HTTPException(status_code=400, detail="يدعم الاستيراد ملفات PDF أو TXT أو MD فقط")

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="الملف فارغ")
    if len(raw_bytes) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="الحد الأقصى لحجم الملف 10 ميجابايت")

    extracted = ""
    if lower_name.endswith(".pdf"):
        try:
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(raw_bytes))
            pages = [page.extract_text() or "" for page in reader.pages]
            extracted = "\n".join(pages).strip()
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=400, detail=f"تعذر قراءة ملف PDF: {exc}") from exc
    else:
        extracted = raw_bytes.decode("utf-8", errors="replace").strip()

    if not extracted or len(extracted) < 20:
        raise HTTPException(
            status_code=400,
            detail="لم يُستخرج نص كافٍ من الملف (تأكد أن ملف PDF نصي وليس صورة ممسوحة ضوئياً).",
        )

    parsed = parse_cv_text(extracted)
    existing = await load_cv_profile(session)
    merged: dict[str, Any] = {
        **existing,
        "full_name": parsed["full_name"] or existing.get("full_name", ""),
        "email": parsed["email"] or existing.get("email", ""),
        "phone": parsed["phone"] or existing.get("phone", ""),
        "experience_years": parsed["experience_years"] or existing.get("experience_years", 0),
        "target_titles": parsed["target_titles"] or existing.get("target_titles", []),
        "skills": parsed["skills"] or existing.get("skills", []),
        "summary": parsed["summary"] or existing.get("summary", ""),
        "experience": parsed["experience"] or existing.get("experience", []),
        "education": parsed["education"] or existing.get("education", []),
        "certifications": parsed["certifications"] or existing.get("certifications", []),
        "languages": parsed["languages"] or existing.get("languages", []),
        "cv_text": parsed["cv_text"],
        "source_filename": filename,
    }
    await save_cv_profile(session, merged)
    await session.commit()
    return {"ok": True, "profile": merged, "extracted_chars": len(extracted)}


@router.post("/search")
async def search_jobs_endpoint(
    req: JobSearchRequest,
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    cv = await load_cv_profile(session) if req.use_cv else {}
    results = await search_live_jobs_and_news(
        req.query, req.location, cv, limit=req.limit, news_only=False
    )
    return {"count": len(results), "results": results}


@router.get("/news/prefs")
async def get_news_prefs_endpoint(
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    return await load_news_prefs(session)


@router.post("/news/favorites")
async def toggle_favorite_news_endpoint(
    req: ToggleFavoriteNewsRequest,
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    prefs = await load_news_prefs(session)
    favs: list[dict[str, Any]] = prefs["favorite_news"]
    clean_url = req.url.strip()
    existing_idx = next((i for i, f in enumerate(favs) if f.get("url") == clean_url), None)
    if existing_idx is not None:
        favs.pop(existing_idx)
        favorited = False
    else:
        favs.insert(
            0,
            {
                "title": req.title.strip(),
                "source": req.source.strip(),
                "url": clean_url,
                "published_at": req.published_at.strip(),
                "saved_at": datetime.now(UTC).isoformat(),
            },
        )
        prefs["favorite_news"] = favs[:200]
        favorited = True
    await save_news_prefs(session, prefs)
    await session.commit()
    return {"ok": True, "favorited": favorited, "prefs": prefs}


@router.post("/news/sources")
async def update_news_source_pref_endpoint(
    req: NewsSourceActionRequest,
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    prefs = await load_news_prefs(session)
    src = req.source.strip()
    fav_sources: list[str] = prefs["favorite_sources"]
    hidden_sources: list[str] = prefs["hidden_sources"]

    if req.action == "favorite":
        if src not in fav_sources:
            fav_sources.append(src)
        hidden_sources = [s for s in hidden_sources if s != src]
    elif req.action == "unfavorite":
        fav_sources = [s for s in fav_sources if s != src]
    elif req.action == "hide":
        if src not in hidden_sources:
            hidden_sources.append(src)
        fav_sources = [s for s in fav_sources if s != src]
    elif req.action == "unhide":
        hidden_sources = [s for s in hidden_sources if s != src]

    prefs["favorite_sources"] = fav_sources
    prefs["hidden_sources"] = hidden_sources
    await save_news_prefs(session, prefs)
    await session.commit()
    return {"ok": True, "prefs": prefs}


@router.get("/news")
async def jobs_news_endpoint(
    q: str = "",
    limit: int = 16,
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    cv = await load_cv_profile(session)
    prefs = await load_news_prefs(session)
    raw_results = await search_live_jobs_and_news(q, "", cv, limit=max(limit, 24), news_only=True)

    fav_urls = {f.get("url") for f in prefs["favorite_news"]}
    fav_sources = set(prefs["favorite_sources"])
    hidden_sources = set(prefs["hidden_sources"])

    filtered: list[dict[str, Any]] = []
    for item in raw_results:
        src = str(item.get("source") or "")
        if src in hidden_sources:
            continue
        annotated = {
            **item,
            "is_favorite_news": item.get("url") in fav_urls,
            "is_favorite_source": src in fav_sources,
        }
        filtered.append(annotated)

    # المصادر المفضّلة أولاً ثم الأعلى تطابقاً
    filtered.sort(
        key=lambda x: (1 if x.get("is_favorite_source") else 0, x.get("match_score", 0)),
        reverse=True,
    )
    filtered = filtered[:limit]
    return {"count": len(filtered), "results": filtered, "prefs": prefs}


@router.get("/saved")
async def get_saved_jobs(
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    return await load_saved_jobs(session)


@router.post("/saved")
async def add_saved_job(
    req: SaveJobRequest,
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    jobs = await load_saved_jobs(session)
    item = {
        "id": f"job_{uuid.uuid4().hex[:10]}",
        **req.model_dump(),
        "saved_at": datetime.now(UTC).isoformat(),
    }
    jobs.insert(0, item)
    await save_saved_jobs(session, jobs[:200])
    await session.commit()
    return {"ok": True, "job": item}


@router.delete("/saved/{job_id}")
async def remove_saved_job(
    job_id: str,
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    jobs = await load_saved_jobs(session)
    filtered = [j for j in jobs if j.get("id") != job_id]
    if len(filtered) == len(jobs):
        raise HTTPException(status_code=404, detail="الوظيفة غير موجودة")
    await save_saved_jobs(session, filtered)
    await session.commit()
    return {"ok": True}
