"""واجهة صيّاد الوظائف والسيرة الذاتية ومصادر أخبار الوظائف (/v1/jobs)."""

import html
import json
import re
import uuid
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote_plus

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.security import require_web_auth
from app.db.base import get_db_session
from app.db.models import Setting

router = APIRouter(prefix="/v1/jobs", tags=["jobs"])

CV_PROFILE_KEY = "sanad_cv_profile_v3"
SAVED_JOBS_KEY = "sanad_saved_jobs_v3"

JOB_NEWS_FEEDS: list[dict[str, str]] = [
    {
        "source": "أخبار الوظائف السعودية (Google News)",
        "url": "https://news.google.com/rss/search?q=%D9%88%D8%B8%D8%A7%D8%A6%D9%81+%D8%A7%D9%84%D8%B3%D8%B9%D9%88%D8%AF%D9%8A%D8%A9+OR+%D8%AC%D8%AF%D8%A7%D8%B1%D8%A7%D8%AA+OR+%D8%AA%D9%85%D9%87%D9%8A%D8%B1&hl=ar&gl=SA&ceid=SA:ar",
    },
    {
        "source": "وظائف التقنية والبرمجة (Google News)",
        "url": "https://news.google.com/rss/search?q=%D9%88%D8%B8%D8%A7%D8%A6%D9%81+%D8%AA%D9%82%D9%86%D9%8A%D8%A9+OR+%D8%A8%D8%B1%D9%85%D8%AC%D8%A9+%D8%A7%D9%84%D8%B3%D8%B9%D9%88%D8%AF%D9%8A%D8%A9&hl=ar&gl=SA&ceid=SA:ar",
    },
]


class CvProfilePayload(BaseModel):
    full_name: str = Field(default="", max_length=120)
    target_titles: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    locations: list[str] = Field(default_factory=lambda: ["الرياض", "جدة", "عن بُعد"])
    experience_years: int = Field(default=0, ge=0, le=50)
    cv_text: str = Field(default="", max_length=25000)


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


async def load_cv_profile(session: AsyncSession) -> dict[str, Any]:
    row = await session.scalar(select(Setting).where(Setting.key == CV_PROFILE_KEY))
    if not row or not row.value_json:
        return {
            "full_name": "",
            "target_titles": [],
            "skills": [],
            "locations": ["الرياض", "جدة", "عن بُعد"],
            "experience_years": 0,
            "cv_text": "",
        }
    try:
        parsed = json.loads(row.value_json)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:  # noqa: BLE001
        return {
            "full_name": "",
            "target_titles": [],
            "skills": [],
            "locations": [],
            "experience_years": 0,
            "cv_text": "",
        }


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
    """جلب وظائف وأخبار وظائف حقيقية من LinkedIn العام وGoogle News RSS بمصادر موثّقة."""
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
        # 1. البحث الحي في LinkedIn Guest Jobs API العام (لا يتطلب تسجيل دخول أو تجاوز حماية)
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

        # 2. جلب أخبار وفرص الوظائف من خلاصات RSS الرسمية (جدارات / تمهير / أخبار التوظيف)
        rss_queries = (
            [
                f"https://news.google.com/rss/search?q={quote_plus(eff_query + ' وظائف')}&hl=ar&gl=SA&ceid=SA:ar"
            ]
            if not news_only
            else [f["url"] for f in JOB_NEWS_FEEDS]
            + [
                f"https://news.google.com/rss/search?q={quote_plus(eff_query)}&hl=ar&gl=SA&ceid=SA:ar"
            ]
        )
        seen_urls: set[str] = {it["url"] for it in items if it.get("url")}
        for rss_url in rss_queries[:3]:
            try:
                r = await client.get(rss_url)
                if r.status_code != 200:
                    continue
                root = ET.fromstring(r.text)
                for node in root.findall(".//item")[:8]:
                    title = (node.findtext("title") or "").strip()
                    link = (node.findtext("link") or "").strip()
                    pub = (node.findtext("pubDate") or "").strip()
                    src_node = node.find("source")
                    source_name = (
                        (src_node.text or "أخبار الوظائف").strip()
                        if src_node is not None
                        else "أخبار الوظائف"
                    )
                    if not title or link in seen_urls:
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


@router.get("/news")
async def jobs_news_endpoint(
    q: str = "",
    limit: int = 12,
    _actor: str = Depends(require_web_auth),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    cv = await load_cv_profile(session)
    results = await search_live_jobs_and_news(q, "", cv, limit=limit, news_only=True)
    return {"count": len(results), "results": results}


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
