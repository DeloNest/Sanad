"""أداة البحث الحي السريع في الويب والأخبار (بدون الحاجة لمفتاح API إضافي، مع تغليف أمني untrusted)."""

import html
import re
import xml.etree.ElementTree as ET
from typing import Any
from urllib.parse import quote_plus, unquote

import httpx
from pydantic import BaseModel, Field

from app.core.safety.sanitize import wrap_untrusted
from app.tools.base import BaseTool


class WebSearchArgs(BaseModel):
    query: str = Field(
        ..., min_length=2, max_length=250, description="عبارة البحث في الويب أو الأخبار"
    )
    limit: int = Field(default=6, ge=1, le=12, description="عدد النتائج المطلوب")


class WebSearchTool(BaseTool):
    name: str = "web_search"
    description: str = "البحث السريع والحي في الإنترنت والأخبار (مثل الأسعار، الأخبار، التوثيق، الأماكن، الشركات، أو أي معلومة حديثة) مع إرجاع المصادر والروابط."
    risk_tier: int = 1
    executor: str = "server"
    returns_untrusted: bool = True
    args_model: type[BaseModel] = WebSearchArgs

    async def run(self, args: BaseModel, ctx: dict[str, Any]) -> dict[str, Any]:
        assert isinstance(args, WebSearchArgs)
        q = args.query.strip()
        results: list[dict[str, str]] = []
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            "Accept-Language": "ar-SA,ar;q=0.9,en;q=0.8",
        }

        async with httpx.AsyncClient(
            timeout=12.0, follow_redirects=True, headers=headers
        ) as client:
            # 1. بحث DuckDuckGo HTML الخفيف والسريع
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
                                    "title": wrap_untrusted(title, source="web_title", ref=href),
                                    "url": href,
                                    "snippet": wrap_untrusted(snip, source="web_snippet", ref=href),
                                }
                            )
            except Exception:  # noqa: BLE001
                pass

            # 2. احتياطي فوري من Google News RSS إن لم تكفِ نتائج الويب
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

        return {"query": q, "count": len(results), "results": results}
