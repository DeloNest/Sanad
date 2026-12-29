"""أداة البحث الحي متعدد المحركات في الويب (SearXNG -> Tavily -> Brave -> DuckDuckGo + Google News RSS)."""

import html
import json
import os
import re
import xml.etree.ElementTree as ET
from typing import Any
from urllib.parse import quote_plus, unquote

import httpx
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.safety.sandbox import SecretVault, validate_outbound_url_async
from app.core.safety.sanitize import wrap_untrusted
from app.db.base import async_session_factory
from app.db.models import Setting
from app.tools.base import BaseTool


class WebSearchArgs(BaseModel):
    query: str = Field(
        ..., min_length=2, max_length=250, description="عبارة البحث في الويب أو الأخبار"
    )
    limit: int = Field(default=6, ge=1, le=12, description="عدد النتائج المطلوب")


async def _search_searxng(
    client: httpx.AsyncClient, base_url: str, query: str, limit: int
) -> list[dict[str, str]]:
    ok, _ = await validate_outbound_url_async(base_url, allow_local_llm=True)
    if not ok:
        return []
    resp = await client.get(
        f"{base_url.rstrip('/')}/search",
        params={"q": query, "format": "json", "language": "ar"},
    )
    if resp.status_code != 200:
        return []
    rows = resp.json().get("results") or []
    out: list[dict[str, str]] = []
    for item in rows[:limit]:
        url = str(item.get("url") or "").strip()
        title = str(item.get("title") or "").strip()
        snip = str(item.get("content") or "").strip()
        if url.startswith("http") and title:
            out.append(
                {
                    "title": wrap_untrusted(title, source="searxng_title", ref=url),
                    "url": url,
                    "snippet": wrap_untrusted(snip, source="searxng_snippet", ref=url),
                }
            )
    return out


async def _search_tavily(
    client: httpx.AsyncClient, api_key: str, query: str, limit: int
) -> list[dict[str, str]]:
    resp = await client.post(
        "https://api.tavily.com/search",
        json={"api_key": api_key, "query": query, "max_results": limit, "search_depth": "basic"},
    )
    if resp.status_code != 200:
        return []
    rows = resp.json().get("results") or []
    out: list[dict[str, str]] = []
    for item in rows[:limit]:
        url = str(item.get("url") or "").strip()
        title = str(item.get("title") or "").strip()
        snip = str(item.get("content") or "").strip()
        if url.startswith("http") and title:
            out.append(
                {
                    "title": wrap_untrusted(title, source="tavily_title", ref=url),
                    "url": url,
                    "snippet": wrap_untrusted(snip, source="tavily_snippet", ref=url),
                }
            )
    return out


async def _search_brave(
    client: httpx.AsyncClient, api_key: str, query: str, limit: int
) -> list[dict[str, str]]:
    resp = await client.get(
        "https://api.search.brave.com/res/v1/web/search",
        headers={"X-Subscription-Token": api_key, "Accept": "application/json"},
        params={"q": query, "count": limit},
    )
    if resp.status_code != 200:
        return []
    rows = (resp.json().get("web") or {}).get("results") or []
    out: list[dict[str, str]] = []
    for item in rows[:limit]:
        url = str(item.get("url") or "").strip()
        title = str(item.get("title") or "").strip()
        snip = str(item.get("description") or "").strip()
        if url.startswith("http") and title:
            out.append(
                {
                    "title": wrap_untrusted(title, source="brave_title", ref=url),
                    "url": url,
                    "snippet": wrap_untrusted(snip, source="brave_snippet", ref=url),
                }
            )
    return out


async def _resolve_search_credentials(session: Any) -> tuple[str, str, str]:
    searxng_url = os.environ.get("SEARXNG_URL", "").strip()
    tavily_key = os.environ.get("TAVILY_API_KEY", "").strip()
    brave_key = os.environ.get("BRAVE_SEARCH_API_KEY", "").strip()
    try:
        if not searxng_url:
            row = await session.scalar(select(Setting).where(Setting.key == "search_config"))
            if row and row.value_json:
                cfg = json.loads(row.value_json)
                if isinstance(cfg, dict):
                    searxng_url = str(cfg.get("searxng_url") or "").strip()
        if not tavily_key:
            tavily_key = await SecretVault.get_secret(session, "search.tavily_api_key") or ""
        if not brave_key:
            brave_key = await SecretVault.get_secret(session, "search.brave_api_key") or ""
    except Exception:  # noqa: BLE001
        pass
    return searxng_url, tavily_key, brave_key


class WebSearchTool(BaseTool):
    name: str = "web_search"
    description: str = (
        "البحث السريع والحي في الإنترنت والأخبار (يدعم SearXNG ذاتي الاستضافة، Tavily، Brave، وDuckDuckGo احتياطياً) "
        "مع إرجاع المصادر والروابط مغلّفة أمنياً."
    )
    risk_tier: int = 1
    executor: str = "server"
    returns_untrusted: bool = True
    args_model: type[BaseModel] = WebSearchArgs

    async def run(self, args: BaseModel, ctx: dict[str, Any]) -> dict[str, Any]:
        assert isinstance(args, WebSearchArgs)
        q = args.query.strip()
        results: list[dict[str, str]] = []
        provider_used = "duckduckgo"
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            "Accept-Language": "ar-SA,ar;q=0.9,en;q=0.8",
        }

        session = ctx.get("session")
        if session is not None:
            searxng_url, tavily_key, brave_key = await _resolve_search_credentials(session)
        else:
            async with async_session_factory() as sess:
                searxng_url, tavily_key, brave_key = await _resolve_search_credentials(sess)

        async with httpx.AsyncClient(
            timeout=12.0, follow_redirects=True, headers=headers
        ) as client:
            if searxng_url:
                try:
                    results = await _search_searxng(client, searxng_url, q, args.limit)
                    if results:
                        provider_used = "searxng"
                except Exception:  # noqa: BLE001
                    pass

            if not results and tavily_key:
                try:
                    results = await _search_tavily(client, tavily_key, q, args.limit)
                    if results:
                        provider_used = "tavily"
                except Exception:  # noqa: BLE001
                    pass

            if not results and brave_key:
                try:
                    results = await _search_brave(client, brave_key, q, args.limit)
                    if results:
                        provider_used = "brave"
                except Exception:  # noqa: BLE001
                    pass

            # الاحتياطي المجاني: DuckDuckGo HTML
            if not results:
                try:
                    r = await client.post(
                        "https://html.duckduckgo.com/html/",
                        data={"q": q, "kl": "xa-ar"},
                    )
                    if r.status_code == 200 and r.text:
                        blocks = re.findall(
                            r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>.*?'
                            r'<a[^>]+class="result__snippet"[^>]*>(.*?)</a>',
                            r.text,
                            flags=re.S,
                        )
                        for raw_href, raw_title, raw_snip in blocks[: args.limit]:
                            href = html.unescape(raw_href)
                            if "uddg=" in href:
                                href = unquote(href.split("uddg=", 1)[1].split("&", 1)[0])
                            title = html.unescape(re.sub(r"<[^>]+>", "", raw_title)).strip()
                            snip = html.unescape(re.sub(r"<[^>]+>", "", raw_snip)).strip()
                            if title and href.startswith("http"):
                                results.append(
                                    {
                                        "title": wrap_untrusted(
                                            title, source="web_title", ref=href
                                        ),
                                        "url": href,
                                        "snippet": wrap_untrusted(
                                            snip, source="web_snippet", ref=href
                                        ),
                                    }
                                )
                except Exception:  # noqa: BLE001
                    pass

            # احتياطي إضافي من Google News RSS
            if len(results) < 3:
                try:
                    rss_url = f"https://news.google.com/rss/search?q={quote_plus(q)}&hl=ar&gl=SA&ceid=SA:ar"
                    r_news = await client.get(rss_url)
                    if r_news.status_code == 200:
                        root = ET.fromstring(r_news.text)
                        for item in root.findall(".//item")[: args.limit - len(results)]:
                            title = (item.findtext("title") or "").strip()
                            link = (item.findtext("link") or "").strip()
                            pub = (item.findtext("pubDate") or "").strip()
                            if title and link:
                                results.append(
                                    {
                                        "title": wrap_untrusted(
                                            title, source="news_title", ref=link
                                        ),
                                        "url": link,
                                        "snippet": pub,
                                    }
                                )
                except Exception:  # noqa: BLE001
                    pass

        return {
            "query": q,
            "provider": provider_used,
            "count": len(results),
            "results": results,
        }
