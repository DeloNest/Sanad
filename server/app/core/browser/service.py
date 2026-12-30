"""خدمة متصفح سند الخاص (Playwright Chromium المعزول بملف دائم منفصل).

المبادئ الأمنية والتشغيلية:
- ملف دائم منفصل تماماً عن متصفح المستخدم (`data/browser_profile`).
- يعتمد على شجرة الوصولية (Accessibility Snapshot) أولاً لتوفير الـ Tokens، ولقطة الشاشة عند الحاجة.
- بث مباشر للمتصفح + زر «استلام التحكم» لتسجيل الدخول ومسح QR وحل CAPTCHA بشرياً (لا يتجاوز CAPTCHA أبداً).
- قائمة مواقع مسموحة + حجب صارم للشبكة الداخلية (SSRF) + سجل تدقيق لكل خطوة.
- يدعم تسجيل خطوات المستخدم أثناء استلام التحكم لإعداد مهارة قابلة للمراجعة («علّمني بالمشاهدة»).
"""

import asyncio
import base64
import contextlib
import json
import os
import random
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.safety.sandbox import validate_outbound_url_async
from app.db.base import async_session_factory
from app.db.models import BrowserAuditStep

SERVICE_SIGNIN_CATALOG: list[dict[str, Any]] = [
    {
        "id": "google",
        "name": "Google",
        "subtitle": "Gmail · تقويم Google · Google Drive",
        "login_url": "https://accounts.google.com/",
        "home_url": "https://mail.google.com/",
        "cookie_domains": ["google.com", "accounts.google.com", "mail.google.com"],
        "category": "productivity",
    },
    {
        "id": "microsoft",
        "name": "Microsoft",
        "subtitle": "Outlook · OneDrive · Microsoft 365",
        "login_url": "https://login.microsoftonline.com/",
        "home_url": "https://outlook.live.com/mail/",
        "cookie_domains": ["live.com", "microsoft.com", "microsoftonline.com", "outlook.com"],
        "category": "productivity",
    },
    {
        "id": "whatsapp",
        "name": "WhatsApp",
        "subtitle": "قراءة الرسائل والرد المباشر عبر WhatsApp Web بموافقتك",
        "login_url": "https://web.whatsapp.com/",
        "home_url": "https://web.whatsapp.com/",
        "cookie_domains": ["web.whatsapp.com", "whatsapp.com"],
        "category": "messaging",
    },
    {
        "id": "telegram",
        "name": "Telegram",
        "subtitle": "قراءة المحادثات والرد عبر Telegram Web بموافقتك",
        "login_url": "https://web.telegram.org/k/",
        "home_url": "https://web.telegram.org/k/",
        "cookie_domains": ["web.telegram.org", "telegram.org"],
        "category": "messaging",
    },
    {
        "id": "linkedin",
        "name": "LinkedIn",
        "subtitle": "البحث عن الوظائف المناسبة لسيرتك والتقديم بموافقتك",
        "login_url": "https://www.linkedin.com/login",
        "home_url": "https://www.linkedin.com/jobs/",
        "cookie_domains": ["linkedin.com"],
        "category": "career",
    },
    {
        "id": "adobe",
        "name": "Adobe",
        "subtitle": "Creative Cloud · Acrobat · المستندات السحابية",
        "login_url": "https://account.adobe.com/",
        "home_url": "https://account.adobe.com/",
        "cookie_domains": ["adobe.com", "adobelogin.com"],
        "category": "creative",
    },
    {
        "id": "notion",
        "name": "Notion",
        "subtitle": "مساحة الملاحظات والمشاريع وقواعد البيانات",
        "login_url": "https://www.notion.so/login",
        "home_url": "https://www.notion.so/",
        "cookie_domains": ["notion.so"],
        "category": "productivity",
    },
    {
        "id": "github",
        "name": "GitHub",
        "subtitle": "المستودعات والمهام والإشعارات البرمجية",
        "login_url": "https://github.com/login",
        "home_url": "https://github.com/",
        "cookie_domains": ["github.com"],
        "category": "developer",
    },
    {
        "id": "instagram",
        "name": "Instagram",
        "subtitle": "الإشعارات والرد السريع عبر الجوال أو المتصفح المعزول بموافقتك",
        "login_url": "https://www.instagram.com/accounts/login/",
        "home_url": "https://www.instagram.com/",
        "cookie_domains": ["instagram.com"],
        "category": "social",
    },
    {
        "id": "facebook",
        "name": "Facebook & Messenger",
        "subtitle": "رسائل Messenger والصفحات عبر إشعارات الجوال أو المتصفح المعزول",
        "login_url": "https://www.facebook.com/login/",
        "home_url": "https://www.facebook.com/",
        "cookie_domains": ["facebook.com", "messenger.com"],
        "category": "social",
    },
    {
        "id": "tiktok",
        "name": "TikTok",
        "subtitle": "متابعة الإشعارات والمسودات عبر المتصفح المعزول بموافقتك",
        "login_url": "https://www.tiktok.com/login",
        "home_url": "https://www.tiktok.com/",
        "cookie_domains": ["tiktok.com"],
        "category": "social",
    },
    {
        "id": "x",
        "name": "X (Twitter)",
        "subtitle": "المتابعة وتجهيز التغريدات والردود بموافقة بشرية",
        "login_url": "https://x.com/i/flow/login",
        "home_url": "https://x.com/home",
        "cookie_domains": ["x.com", "twitter.com"],
        "category": "social",
    },
    {
        "id": "canva",
        "name": "Canva",
        "subtitle": "التصاميم والعروض التقديمية السحابية",
        "login_url": "https://www.canva.com/login",
        "home_url": "https://www.canva.com/",
        "cookie_domains": ["canva.com"],
        "category": "creative",
    },
    {
        "id": "slack",
        "name": "Slack",
        "subtitle": "قنوات العمل والرسائل السريعة للفريق",
        "login_url": "https://slack.com/signin",
        "home_url": "https://app.slack.com/",
        "cookie_domains": ["slack.com"],
        "category": "productivity",
    },
    {
        "id": "discord",
        "name": "Discord",
        "subtitle": "الخوادم والمحادثات التقنية والمجتمعات",
        "login_url": "https://discord.com/login",
        "home_url": "https://discord.com/channels/@me",
        "cookie_domains": ["discord.com"],
        "category": "social",
    },
]


class SanadBrowserService:
    """مدير جلسة متصفح Playwright المعزولة لسند."""

    def __init__(self, profile_dir: Path | None = None) -> None:
        self.profile_dir = profile_dir or self._resolve_profile_dir()
        self.session_id = f"brw_{uuid.uuid4().hex[:10]}"
        self.allowlist: list[str] = []
        self.human_control: bool = False
        self.recording: bool = False
        self.recorded_steps: list[dict[str, Any]] = []
        self._playwright: Any = None
        self._browser: Any = None
        self._context: Any = None
        self._page: Any = None
        self._native_signin_proc: Any = None
        self._lock = asyncio.Lock()

    @staticmethod
    def _resolve_profile_dir() -> Path:
        data_dir = Path("/data")
        if data_dir.is_dir() and os.access(data_dir, os.W_OK):
            return data_dir / "browser_profile"
        return Path("data/browser_profile")

    @property
    def storage_state_path(self) -> Path:
        return self.profile_dir / "storage_state.json"

    async def save_session_state(self) -> bool:
        """حفظ حالة تسجيل الدخول والكوكيز و IndexedDB (ضروري لواتساب ويب في Docker) بشكل دائم."""
        if self._context is None:
            return False
        try:
            self.profile_dir.mkdir(parents=True, exist_ok=True)
            try:
                await self._context.storage_state(
                    path=str(self.storage_state_path),
                    indexed_db=True,
                )
            except TypeError:
                await self._context.storage_state(path=str(self.storage_state_path))
            return True
        except Exception:  # noqa: BLE001
            return False

    def get_runtime_diagnostics(self) -> dict[str, Any]:
        """فحص جاهزية مكتبة Playwright وحاوية المتصفح لتوفير سياق دقيق للوكيل."""
        import importlib.util

        pw_installed = importlib.util.find_spec("playwright") is not None
        ws_endpoint = os.environ.get("BROWSER_WS_ENDPOINT", "").strip()
        return {
            "playwright_installed": pw_installed,
            "ws_endpoint": ws_endpoint or None,
            "running": self.is_running,
            "profile_dir": str(self.profile_dir),
            "has_saved_state": self.storage_state_path.is_file(),
        }

    @property
    def is_running(self) -> bool:
        if self._page is None:
            return False
        try:
            return not bool(self._page.is_closed())
        except Exception:  # noqa: BLE001
            return False

    async def _force_reset(self) -> None:
        """تنظيف كامل لمقابض Playwright الميتة أو المغلقة لمنع أخطاء WriteUnixTransport."""
        ctx, brw, pw = self._context, self._browser, self._playwright
        self._page = None
        self._context = None
        self._browser = None
        self._playwright = None
        if ctx is not None:
            with contextlib.suppress(Exception):
                await ctx.close()
        if brw is not None:
            with contextlib.suppress(Exception):
                await brw.close()
        if pw is not None:
            with contextlib.suppress(Exception):
                await pw.stop()

    async def _log_step(self, actor: str, action: str, url: str, detail: str = "") -> None:
        with contextlib.suppress(Exception):
            async with async_session_factory() as session:
                session.add(
                    BrowserAuditStep(
                        session_id=self.session_id,
                        actor=actor,
                        action=action,
                        url=url[:500],
                        detail=detail[:500] if detail else None,
                        ts=datetime.now(UTC).isoformat(),
                    )
                )
                await session.commit()

    async def start(self) -> dict[str, Any]:
        """تشغيل متصفح Chromium في الخلفية بملف دائم منفصل مع حماية كاملة من تلف قناة الاتصال."""
        async with self._lock:
            if self.is_running:
                try:
                    return {"running": True, "url": self._page.url}
                except Exception:  # noqa: BLE001
                    await self._force_reset()
            elif (
                self._playwright is not None
                or self._context is not None
                or self._browser is not None
            ):
                await self._force_reset()

            try:
                from playwright.async_api import async_playwright
            except ImportError as e:
                raise RuntimeError(
                    "مكتبة Playwright غير مثبتة بعد. ثبّتها عبر: uv add playwright && playwright install chromium"
                ) from e

            self.profile_dir.mkdir(parents=True, exist_ok=True)
            try:
                self._playwright = await async_playwright().start()
            except Exception as exc:  # noqa: BLE001
                await self._force_reset()
                raise RuntimeError(f"تعذر تشغيل محرك Playwright على الخادم: {exc}") from exc

            ws_endpoint = os.environ.get("BROWSER_WS_ENDPOINT", "").strip()
            if ws_endpoint:
                try:
                    self._browser = await self._playwright.chromium.connect(
                        ws_endpoint, timeout=15000
                    )
                    ctx_kwargs: dict[str, Any] = {
                        "viewport": {"width": 1280, "height": 800},
                        "locale": "ar-SA",
                        "timezone_id": "Asia/Riyadh",
                        "user_agent": (
                            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                        ),
                    }
                    if self.storage_state_path.is_file():
                        ctx_kwargs["storage_state"] = str(self.storage_state_path)
                    self._context = await self._browser.new_context(**ctx_kwargs)
                except Exception as exc:  # noqa: BLE001
                    await self._force_reset()
                    raise RuntimeError(
                        f"تعذر الاتصال بحاوية متصفح سند ({ws_endpoint}). "
                        "تأكد أن خدمة browser في docker-compose.yml تعمل بصورة mcr.microsoft.com/playwright:v1.66.0-noble. "
                        f"التفاصيل: {exc}"
                    ) from exc
            else:
                launch_kwargs: dict[str, Any] = {
                    "user_data_dir": str(self.profile_dir.resolve()),
                    "headless": True,
                    "viewport": {"width": 1280, "height": 800},
                    "locale": "ar-SA",
                    "timezone_id": "Asia/Riyadh",
                    "args": ["--disable-blink-features=AutomationControlled"],
                    "user_agent": (
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                    ),
                }
                native_exe = self._find_windows_browser_exe() if sys.platform == "win32" else None
                attempts: list[dict[str, Any]] = []
                if native_exe:
                    kw_native = dict(launch_kwargs)
                    kw_native["executable_path"] = native_exe
                    attempts.append(kw_native)
                if sys.platform == "win32":
                    for ch in ("msedge", "chrome"):
                        kw_ch = dict(launch_kwargs)
                        kw_ch["channel"] = ch
                        attempts.append(kw_ch)
                attempts.append(dict(launch_kwargs))

                last_err: Exception | None = None
                for kw in attempts:
                    try:
                        self._context = await self._playwright.chromium.launch_persistent_context(
                            **kw
                        )
                        last_err = None
                        break
                    except Exception as exc:  # noqa: BLE001
                        last_err = exc
                if last_err is not None:
                    await self._force_reset()
                    raise last_err

            self._page = (
                self._context.pages[0] if self._context.pages else await self._context.new_page()
            )

            async def _route_guard(route: Any) -> None:
                ok, _ = await validate_outbound_url_async(
                    route.request.url,
                    allowlist=self.allowlist or None,
                    allow_local_llm=False,
                )
                if not ok:
                    await route.abort("blockedbyclient")
                else:
                    await route.continue_()

            await self._page.route("**/*", _route_guard)
            await self._log_step("system", "browser_started", "about:blank")
            return {"running": True, "url": self._page.url}

    async def stop(self) -> None:
        async with self._lock:
            if self._context is not None:
                await self.save_session_state()
            await self._force_reset()

    async def navigate(self, url: str, actor: str = "agent") -> dict[str, Any]:
        """الانتقال إلى رابط بعد التحقق الصارم من القائمة المسموحة وحجب الشبكة الداخلية مع استعادة تلقائية عند انقطاع القناة."""
        ok, reason = await validate_outbound_url_async(
            url,
            allowlist=self.allowlist or None,
            allow_local_llm=False,
        )
        if not ok:
            await self._log_step(actor, "navigate_blocked", url, reason)
            raise PermissionError(reason)

        title = ""
        for attempt in range(2):
            if not self.is_running:
                await self.start()
            assert self._page is not None
            try:
                await self._page.goto(url, wait_until="domcontentloaded", timeout=25000)
                title = await self._page.title()
                break
            except Exception as exc:  # noqa: BLE001
                err_low = str(exc).lower()
                if attempt == 0 and any(
                    k in err_low
                    for k in (
                        "handler is closed",
                        "writeunixtransport",
                        "target closed",
                        "connection closed",
                        "browser has been closed",
                    )
                ):
                    await self._force_reset()
                    continue
                raise

        assert self._page is not None
        await self._log_step(actor, "navigate", self._page.url, title)
        if self.recording and actor == "human_takeover":
            self.recorded_steps.append({"action": "navigate", "url": self._page.url})
        return {"url": self._page.url, "title": title}

    async def get_accessibility_snapshot(self) -> dict[str, Any]:
        """استخراج شجرة الوصولية الخفيفة (Accessibility Tree) أولاً قبل اللجوء للقطة الشاشة."""
        if self._page is None:
            return {"running": False, "snapshot": None}
        snap = await self._page.accessibility.snapshot()
        return {"running": True, "url": self._page.url, "snapshot": snap}

    async def screenshot_base64(self) -> str:
        """التقاط إطار JPEG مضغوط للبث المباشر أو عند الحاجة البصرية."""
        if self._page is None:
            return ""
        raw = await self._page.screenshot(type="jpeg", quality=65)
        return base64.b64encode(raw).decode("ascii")

    async def human_action(self, action: str, params: dict[str, Any]) -> dict[str, Any]:
        """تنفيذ إجراء بشري مباشر أثناء وضع «استلام التحكم» (تسجيل دخول / QR / CAPTCHA)."""
        if not self.human_control:
            raise PermissionError("فعّل وضع «استلام التحكم» أولاً للتفاعل المباشر مع المتصفح")
        if self._page is None:
            raise RuntimeError("المتصفح غير مشغّل حالياً")

        if action == "click":
            x, y = float(params.get("x", 0)), float(params.get("y", 0))
            await self._page.mouse.click(x, y)
        elif action == "type":
            text = str(params.get("text", ""))
            await self._page.keyboard.type(text)
        elif action == "press":
            key = str(params.get("key", "Enter"))
            await self._page.keyboard.press(key)
        elif action == "scroll":
            dy = float(params.get("delta_y", 300))
            await self._page.mouse.wheel(0, dy)
        elif action == "navigate":
            return await self.navigate(str(params.get("url", "")), actor="human_takeover")
        else:
            raise ValueError(f"Unsupported browser action: {action}")

        await self._log_step("human_takeover", action, self._page.url, str(params)[:120])
        await self.save_session_state()
        if self.recording:
            self.recorded_steps.append({"action": action, "params": params, "url": self._page.url})
        return {"ok": True, "url": self._page.url}

    async def read_page_text(self, max_chars: int = 6000) -> dict[str, Any]:
        """استخراج نص الصفحة المنظّم والعناصر التفاعلية ليقرأها الوكيل بدقة وأقل استهلاك Tokens."""
        if self._page is None:
            return {"running": False, "url": "", "title": "", "text": ""}
        title = await self._page.title()
        url = self._page.url
        try:
            body_text = await self._page.evaluate(
                "() => (document.body && document.body.innerText) ? document.body.innerText : ''"
            )
        except Exception:  # noqa: BLE001
            body_text = ""
        cleaned = "\n".join(line.strip() for line in str(body_text).splitlines() if line.strip())
        return {
            "running": True,
            "url": url,
            "title": title,
            "text": cleaned[:max_chars],
            "truncated": len(cleaned) > max_chars,
        }

    async def get_indexed_dom(self, max_elements: int = 80, max_text: int = 4500) -> dict[str, Any]:
        """أسلوب browser-use / Playwright MCP: ترقيم جميع العناصر التفاعلية المرئية على الشاشة [1]..[N] ليتفاعل معها الوكيل بدقة على أي موقع بدون CSS Selectors ثابتة."""
        if self._page is None:
            return {"running": False, "url": "", "title": "", "elements": [], "text": ""}
        title = await self._page.title()
        url = self._page.url
        js = """(maxEl) => {
            const sels = 'a, button, input, textarea, select, [role="button"], [role="link"], [role="textbox"], [role="menuitem"], [contenteditable="true"]';
            const nodes = Array.from(document.querySelectorAll(sels));
            const out = [];
            let idx = 1;
            for (const el of nodes) {
                if (idx > maxEl) break;
                const rect = el.getBoundingClientRect();
                const style = window.getComputedStyle(el);
                if (rect.width < 4 || rect.height < 4 || style.visibility === 'hidden' || style.display === 'none' || style.opacity === '0') continue;
                const label = (
                    el.getAttribute('aria-label') ||
                    el.getAttribute('data-tooltip') ||
                    el.getAttribute('placeholder') ||
                    el.getAttribute('title') ||
                    el.innerText ||
                    el.value ||
                    ''
                ).replace(/\\s+/g, ' ').trim().slice(0, 90);
                if (!label && el.tagName !== 'INPUT' && el.tagName !== 'TEXTAREA') continue;
                el.setAttribute('data-sanad-id', String(idx));
                const role = el.getAttribute('role') || el.tagName.toLowerCase();
                const typeAttr = el.getAttribute('type') ? `(${el.getAttribute('type')})` : '';
                out.push(`[${idx}] ${role}${typeAttr}: "${label}"`);
                idx++;
            }
            const bodyText = (document.body && document.body.innerText) ? document.body.innerText : '';
            return { elements: out, bodyText };
        }"""
        try:
            data = await self._page.evaluate(js, max_elements)
        except Exception:  # noqa: BLE001
            data = {"elements": [], "bodyText": ""}
        cleaned = "\n".join(
            line.strip() for line in str(data.get("bodyText", "")).splitlines() if line.strip()
        )
        return {
            "running": True,
            "url": url,
            "title": title,
            "elements_count": len(data.get("elements", [])),
            "interactive_elements": "\n".join(data.get("elements", [])),
            "text": cleaned[:max_text],
        }

    async def interact_by_index(
        self,
        index: int,
        action: str = "click",
        text: str | None = None,
        press_enter: bool = False,
    ) -> dict[str, Any]:
        """النقر أو الكتابة في عنصر مرقّم [index] مباشرة بأسلوب browser-use مع وتيرة بشرية وتحديث اللقطة."""
        if self._page is None:
            raise RuntimeError("المتصفح غير مشغّل حالياً. استخدم browser_open أولاً.")
        loc = self._page.locator(f'[data-sanad-id="{index}"]').first
        if await loc.count() == 0:
            raise ValueError(
                f"العنصر رقم [{index}] غير موجود في الصفحة الحالية؛ استدعِ browser_read لتحديث الأرقام."
            )
        await loc.scroll_into_view_if_needed(timeout=5000)
        await self._human_pause(0.25, 0.55)
        if action == "click":
            await loc.click(timeout=10000)
        elif action == "type" and text is not None:
            await loc.click(timeout=10000)
            await self._human_type(text)
            if press_enter:
                await self._page.keyboard.press("Enter")
        elif action == "clear_and_type" and text is not None:
            await loc.click(timeout=10000)
            await self._page.keyboard.press("Control+A")
            await self._page.keyboard.press("Backspace")
            await self._human_type(text)
            if press_enter:
                await self._page.keyboard.press("Enter")
        else:
            raise ValueError(f"إجراء غير مدعوم: {action}")

        await self._page.wait_for_timeout(1000)
        await self.save_session_state()
        await self._log_step("agent", f"indexed_{action}", self._page.url, f"index={index}")
        return await self.get_indexed_dom()

    async def agent_interact(
        self,
        action: str,
        selector: str | None = None,
        text: str | None = None,
        key: str | None = None,
        delta_y: int = 500,
    ) -> dict[str, Any]:
        """تنفيذ خطوة تصفح منظّمة للوكيل (بحث / قراءة / تمرير / نقر) مع سجل تدقيق وحفظ جلسة."""
        if self._page is None:
            await self.start()
        assert self._page is not None

        if action == "click" and selector:
            locator = self._page.locator(selector).first
            if await locator.count() == 0:
                locator = self._page.get_by_text(selector, exact=False).first
            await locator.click(timeout=10000)
        elif action == "fill" and selector and text is not None:
            locator = self._page.locator(selector).first
            await locator.fill(text, timeout=10000)
        elif action == "type_human" and text is not None:
            if selector:
                await self._page.locator(selector).first.click(timeout=10000)
            await self._page.keyboard.type(text, delay=45)
        elif action == "press":
            await self._page.keyboard.press(key or "Enter")
        elif action == "scroll":
            await self._page.mouse.wheel(0, delta_y)
        else:
            raise ValueError(f"Unsupported agent browser action: {action}")

        await self._page.wait_for_timeout(400)
        await self.save_session_state()
        await self._log_step("agent", action, self._page.url, f"selector={selector or ''}"[:120])
        return await self.read_page_text(max_chars=4000)

    async def send_web_messenger_reply(
        self,
        platform: str,
        recipient: str,
        message: str,
    ) -> dict[str, Any]:
        """إرسال رسالة فردية عبر WhatsApp Web أو Telegram Web بعد الموافقة البشرية HITL وبوتيرة طبيعية."""
        if self._page is None:
            await self.start()
        assert self._page is not None

        plat = platform.lower().strip()
        if plat in ("whatsapp", "whatsapp_web"):
            if "web.whatsapp.com" not in self._page.url:
                await self.navigate("https://web.whatsapp.com", actor="agent")
            # انتظار تحميل قائمة محادثات واتساب ويب فعلياً (حتى 20 ثانية عند التشغيل البارد)
            pane = self._page.locator(
                "#pane-side, div[aria-label*='قائمة الدردشات'], div[aria-label*='Chat list']"
            ).first
            try:
                await pane.wait_for(state="visible", timeout=20000)
            except Exception as e:  # noqa: BLE001
                raise RuntimeError("واتساب ويب غير جاهز أو يحتاج إعادة ربط QR.") from e

            # 1. إن كان اسم المستلم ظاهراً مباشرة في القائمة الجانبية، ننقر عليه مباشرة
            direct_chat = pane.get_by_text(recipient, exact=False).first
            if await direct_chat.count() > 0:
                await self._human_pause(0.3, 0.6)
                await direct_chat.click(timeout=8000)
            else:
                # 2. البحث في مربع بحث واتساب ويب (دعم كامل لكل إصدارات واتساب 2025/2026)
                search = self._page.locator(
                    'div[role="textbox"][aria-label*="بحث"], '
                    'div[role="textbox"][aria-label*="Search"], '
                    'input[aria-label*="بحث"], '
                    'input[aria-label*="Search"], '
                    'div[contenteditable="true"][data-tab="3"], '
                    'div[role="textbox"]'
                ).first
                await search.wait_for(state="visible", timeout=10000)
                await search.click(timeout=8000)
                await self._human_pause(0.3, 0.6)
                await self._page.keyboard.press("Control+A")
                await self._page.keyboard.press("Backspace")
                await self._human_type(recipient)
                await self._human_pause(1.2, 1.8)
                hit = pane.get_by_text(recipient, exact=False).first
                if await hit.count() > 0:
                    await hit.click(timeout=8000)
                else:
                    await self._page.keyboard.press("Enter")

            await self._human_pause(0.7, 1.2)
            msg_box = self._page.locator(
                'footer div[contenteditable="true"][role="textbox"], '
                'footer div[contenteditable="true"][data-tab="10"], '
                'footer div[contenteditable="true"]'
            ).last
            await msg_box.wait_for(state="visible", timeout=12000)
            await msg_box.click(timeout=8000)
            await self._human_type(message)
            await self._human_pause(0.3, 0.6)
            await self._page.keyboard.press("Enter")
            await self._page.wait_for_timeout(1200)
        elif plat in ("telegram", "telegram_web"):
            if "web.telegram.org" not in self._page.url:
                await self.navigate("https://web.telegram.org/k/", actor="agent")
                await self._page.wait_for_timeout(3000)
            search = self._page.locator('input[type="text"], input.input-search-input').first
            await search.click(timeout=10000)
            await search.fill(recipient)
            await self._page.wait_for_timeout(1200)
            await self._page.keyboard.press("Enter")
            await self._page.wait_for_timeout(900)
            msg_box = self._page.locator('div.input-message-input[contenteditable="true"]').first
            await msg_box.click(timeout=10000)
            await self._page.keyboard.type(message, delay=45)
            await self._page.keyboard.press("Enter")
        else:
            raise ValueError(f"Unsupported web messenger platform: {platform}")

        await self.save_session_state()
        await self._log_step("agent", f"{plat}_reply_sent", self._page.url, f"to={recipient[:60]}")
        return {"ok": True, "platform": plat, "recipient": recipient}

    async def send_web_email(
        self,
        provider: str,
        to_addr: str,
        subject: str,
        body: str,
    ) -> dict[str, Any]:
        """إرسال بريد إلكتروني فعلي عبر Gmail أو Outlook في متصفح سند الدائم بعد موافقة المستخدم (HITL)."""
        from urllib.parse import quote

        if self._page is None:
            await self.start()
        assert self._page is not None

        prov = provider.lower().strip()
        if prov == "google":
            compose_url = (
                "https://mail.google.com/mail/u/0/?view=cm&fs=1&tf=1"
                f"&to={quote(to_addr)}&su={quote(subject)}&body={quote(body)}"
            )
            await self.navigate(compose_url, actor="agent")
            if "accounts.google.com" in self._page.url:
                raise RuntimeError(
                    "انتهت جلسة Google في المتصفح الدائم؛ أعد تسجيل الدخول من «الحسابات والخدمات»."
                )

            # زر الإرسال الفعلي في Gmail دائماً يحمل اختصار (Ctrl-Enter) في data-tooltip أو aria-label بكل اللغات
            send_btn = self._page.locator(
                'div[role="button"][data-tooltip*="Enter"], '
                'div[role="button"][aria-label*="Enter"], '
                'div[role="button"][aria-label="إرسال"], '
                'div[role="button"][aria-label="Send"]'
            ).first
            try:
                await send_btn.wait_for(state="visible", timeout=20000)
            except Exception as e:  # noqa: BLE001
                cur_title = await self._page.title()
                raise RuntimeError(
                    f"لم تظهر نافذة إنشاء الرسالة في Gmail (الصفحة الحالية: {cur_title}). تأكد من تسجيل الدخول في Google."
                ) from e

            await self._human_pause(0.6, 1.1)
            # التركيز داخل حقل النص أولاً ثم النقر الفعلي على زر الإرسال (أو Ctrl+Enter)
            await send_btn.click(timeout=10000)

            # التحقق الفعلي من تأكيد Gmail للإرسال (لا إعلان نجاح وهمي أبداً!)
            confirmed = False
            for _ in range(12):
                await self._page.wait_for_timeout(1000)
                body_txt = await self._page.evaluate(
                    "() => (document.body && document.body.innerText) ? document.body.innerText : ''"
                )
                if (
                    "تم إرسال الرسالة" in body_txt
                    or "Message sent" in body_txt
                    or "عرض الرسالة" in body_txt
                    or "View message" in body_txt
                    or await send_btn.count() == 0
                ):
                    confirmed = True
                    break
            if not confirmed:
                # محاولة أخيرة باختصار Gmail الرسمي Ctrl+Enter داخل مربع الرسالة
                msg_box = self._page.locator('div[role="textbox"][aria-label]').last
                if await msg_box.count() > 0:
                    await msg_box.click(timeout=5000)
                    await self._page.keyboard.press("Control+Enter")
                    await self._page.wait_for_timeout(3000)
                    body_txt = await self._page.evaluate(
                        "() => (document.body && document.body.innerText) ? document.body.innerText : ''"
                    )
                    if (
                        "تم إرسال الرسالة" in body_txt
                        or "Message sent" in body_txt
                        or "عرض الرسالة" in body_txt
                        or await send_btn.count() == 0
                    ):
                        confirmed = True
            if not confirmed:
                raise RuntimeError(
                    "تم النقر على إرسال لكن لم يظهر تأكيد الإرسال من Gmail. افتح «المتصفح الدائم» لمعاينة النافذة."
                )
        elif prov == "microsoft":
            compose_url = (
                "https://outlook.live.com/mail/0/deeplink/compose"
                f"?to={quote(to_addr)}&subject={quote(subject)}&body={quote(body)}"
            )
            await self.navigate(compose_url, actor="agent")
            send_btn = self._page.locator(
                'button[aria-label*="Send"], button[aria-label*="إرسال"], button[title*="Send"], button[title*="إرسال"]'
            ).first
            try:
                await send_btn.wait_for(state="visible", timeout=20000)
            except Exception as e:  # noqa: BLE001
                raise RuntimeError(
                    "لم يظهر زر الإرسال في Outlook Web. تأكد من تسجيل الدخول."
                ) from e
            await self._human_pause(0.5, 1.0)
            await send_btn.click(timeout=10000)
            await self._page.wait_for_timeout(3000)
        else:
            raise ValueError(f"Unsupported browser email provider: {provider}")

        await self.save_session_state()
        await self._log_step("agent", f"{prov}_email_sent", self._page.url, f"to={to_addr[:60]}")
        return {"ok": True, "provider": prov, "to": to_addr, "subject": subject}

    async def _human_pause(self, low: float = 0.45, high: float = 1.35) -> None:
        """وقفة طبيعية قصيرة بين الخطوات لتقليد وتيرة التصفح البشري الهادئ."""
        await asyncio.sleep(random.uniform(low, high))

    async def _human_type(self, text: str) -> None:
        """كتابة طبيعية متدرجة حرفاً بحرف بسرعة بشرية متفاوتة."""
        assert self._page is not None
        for ch in text:
            await self._page.keyboard.type(ch, delay=random.randint(35, 95))

    def list_services_status(self) -> list[dict[str, Any]]:
        """قراءة الخدمات المتاحة ومعرفة أيها مسجّل الدخول فعلياً من ملف الجلسة الدائم."""
        cookie_hosts: set[str] = set()
        if self.storage_state_path.is_file():
            with contextlib.suppress(Exception):
                raw = json.loads(self.storage_state_path.read_text(encoding="utf-8"))
                for ck in raw.get("cookies", []):
                    dom = str(ck.get("domain", "")).lstrip(".").lower()
                    if dom:
                        cookie_hosts.add(dom)
                for orig in raw.get("origins", []):
                    origin = str(orig.get("origin", "")).lower()
                    if origin and orig.get("localStorage"):
                        cookie_hosts.add(origin)

        # ملف تتبع الجلسات المعتمدة من المستخدم
        connected_file = self.profile_dir / "connected_services.json"
        manual_connected: dict[str, str] = {}
        if connected_file.is_file():
            with contextlib.suppress(Exception):
                manual_connected = json.loads(connected_file.read_text(encoding="utf-8"))

        out: list[dict[str, Any]] = []
        for svc in SERVICE_SIGNIN_CATALOG:
            has_cookie = any(any(d in host for host in cookie_hosts) for d in svc["cookie_domains"])
            connected = bool(has_cookie or svc["id"] in manual_connected)
            out.append(
                {
                    **svc,
                    "connected": connected,
                    "connected_at": manual_connected.get(svc["id"]),
                    "supports_native_window": sys.platform == "win32"
                    and not os.environ.get("BROWSER_WS_ENDPOINT", "").strip(),
                }
            )
        return out

    @staticmethod
    def _find_windows_browser_exe() -> str | None:
        """العثور على متصفح Edge أو Chrome أو Brave الحقيقي المثبّت على ويندوز عبر السجل والمسارات."""
        import shutil

        if sys.platform == "win32":
            with contextlib.suppress(Exception):
                import winreg

                for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                    for exe in ("msedge.exe", "chrome.exe", "brave.exe"):
                        with (
                            contextlib.suppress(OSError),
                            winreg.OpenKey(
                                root, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}"
                            ) as k,
                        ):
                            val, _ = winreg.QueryValueEx(k, "")
                            if val and Path(val).is_file():
                                return str(val)

        for name in ("msedge", "chrome", "brave"):
            found = shutil.which(name)
            if found and Path(found).is_file():
                return found

        candidates = [
            Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"))
            / "Microsoft/Edge/Application/msedge.exe",
            Path(os.environ.get("PROGRAMFILES", r"C:\Program Files"))
            / "Microsoft/Edge/Application/msedge.exe",
            Path(os.environ.get("PROGRAMFILES", r"C:\Program Files"))
            / "Google/Chrome/Application/chrome.exe",
            Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"))
            / "Google/Chrome/Application/chrome.exe",
            Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/Application/chrome.exe",
            Path(os.environ.get("PROGRAMFILES", r"C:\Program Files"))
            / "BraveSoftware/Brave-Browser/Application/brave.exe",
        ]
        for c in candidates:
            if c.is_file():
                return str(c)
        return None

    async def open_service_signin(self, service_id: str) -> dict[str, Any]:
        """فتح صفحة تسجيل الدخول الرسمية للخدمة بمتصفح حقيقي (Edge/Chrome على ويندوز أو البث الحي على السيرفر)."""
        svc = next((s for s in SERVICE_SIGNIN_CATALOG if s["id"] == service_id), None)
        if not svc:
            raise ValueError(f"الخدمة غير معروفة: {service_id}")

        login_url = svc["login_url"]
        ws_endpoint = os.environ.get("BROWSER_WS_ENDPOINT", "").strip()

        # على ويندوز المحلي: نفتح متصفح Edge أو Chrome الحقيقي مباشرة بملف سند الدائم (بصمة إنسان 100% بدون أي علامة أتمتة)
        if sys.platform == "win32" and not ws_endpoint:
            await self.stop()
            self.profile_dir.mkdir(parents=True, exist_ok=True)
            native_exe = self._find_windows_browser_exe()
            if native_exe:
                import subprocess

                proc = subprocess.Popen(
                    [
                        native_exe,
                        f"--user-data-dir={self.profile_dir.resolve()}",
                        "--no-first-run",
                        "--no-default-browser-check",
                        "--new-window",
                        login_url,
                    ],
                    close_fds=True,
                )
                self._native_signin_proc = proc
                self.human_control = True
                await self._log_step(
                    "human_signin",
                    f"open_{service_id}",
                    login_url,
                    f"native_exe={Path(native_exe).name}",
                )
                return {
                    "ok": True,
                    "mode": "native_window",
                    "service": svc["name"],
                    "url": login_url,
                    "message": f"تم فتح متصفح {Path(native_exe).stem} الرسمي على صفحة {svc['name']}. سجّل دخولك ثم اضغط «تم تسجيل الدخول — حفظ الجلسة».",
                }

            from playwright.async_api import async_playwright

            self._playwright = await async_playwright().start()
            self._context = await self._playwright.chromium.launch_persistent_context(
                user_data_dir=str(self.profile_dir.resolve()),
                headless=False,
                viewport={"width": 1200, "height": 780},
                locale="ar-SA",
                timezone_id="Asia/Riyadh",
                args=["--disable-blink-features=AutomationControlled"],
            )
            self._page = (
                self._context.pages[0] if self._context.pages else await self._context.new_page()
            )
            self.human_control = True
            await self._page.goto(login_url, wait_until="domcontentloaded", timeout=30000)
            await self._log_step(
                "human_signin", f"open_{service_id}", login_url, "playwright_headed"
            )
            return {
                "ok": True,
                "mode": "native_window",
                "service": svc["name"],
                "url": login_url,
                "message": f"تم فتح صفحة تسجيل الدخول الرسمية لـ {svc['name']}. سجّل دخولك ثم اضغط «تم الدخول — حفظ الجلسة».",
            }

        # على Docker / Linux Server: نفتحها في المتصفح المدمج ونفعّل «استلام التحكم» تلقائياً
        await self.start()
        self.human_control = True
        await self.navigate(login_url, actor="human_takeover")
        return {
            "ok": True,
            "mode": "embedded_stream",
            "service": svc["name"],
            "url": login_url,
            "message": f"تم فتح صفحة {svc['name']} داخل المتصفح الحي. سجّل دخولك ثم اضغط «تم الدخول — حفظ الجلسة».",
        }

    async def complete_service_signin(self, service_id: str) -> dict[str, Any]:
        """حفظ جلسة تسجيل الدخول بعد إكمال المستخدم للدخول الرسمي."""
        saved = await self.save_session_state()
        proc = getattr(self, "_native_signin_proc", None)
        if proc is not None:
            with contextlib.suppress(Exception):
                if proc.poll() is None:
                    proc.terminate()
            self._native_signin_proc = None
        self.profile_dir.mkdir(parents=True, exist_ok=True)
        connected_file = self.profile_dir / "connected_services.json"
        data: dict[str, str] = {}
        if connected_file.is_file():
            with contextlib.suppress(Exception):
                data = json.loads(connected_file.read_text(encoding="utf-8"))
        data[service_id] = datetime.now(UTC).isoformat()
        connected_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        self.human_control = False
        # إذا كان على ويندوز بنافذة ظاهرة، نغلق النافذة بأمان بعد حفظ الكوكيز في browser_profile
        if sys.platform == "win32" and not os.environ.get("BROWSER_WS_ENDPOINT", "").strip():
            await self.stop()
        return {"ok": True, "saved": saved, "service_id": service_id}

    async def current_frame_payload(self) -> dict[str, Any]:
        """إرجاع لقطة الشاشة الحية مع الرابط والعنوان الحاليين للمتصفح المصغّر داخل المحادثة."""
        img = await self.screenshot_base64()
        url = ""
        title = ""
        if self._page is not None:
            url = self._page.url
            with contextlib.suppress(Exception):
                title = await self._page.title()
        return {"running": self.is_running, "url": url, "title": title, "image_b64": img}

    async def live_interact(
        self,
        action: str,
        x_ratio: float | None = None,
        y_ratio: float | None = None,
        text: str | None = None,
        key: str | None = None,
        delta_y: int = 420,
        url: str | None = None,
    ) -> dict[str, Any]:
        """تفاعل بشري مباشر داخل المتصفح المصغّر المدمج في المحادثة (نقر بالإحداثيات / كتابة / تمرير / تنقل)."""
        if self._page is None:
            await self.start()
        assert self._page is not None

        if action == "navigate" and url:
            await self.navigate(url, actor="human_inline")
        elif action == "click_xy" and x_ratio is not None and y_ratio is not None:
            vp = self._page.viewport_size or {"width": 1280, "height": 800}
            x = max(1.0, min(float(vp["width"]) - 1.0, x_ratio * float(vp["width"])))
            y = max(1.0, min(float(vp["height"]) - 1.0, y_ratio * float(vp["height"])))
            await self._page.mouse.click(x, y)
            await self._page.wait_for_timeout(450)
        elif action == "type" and text is not None:
            await self._page.keyboard.type(text, delay=25)
            if key:
                await self._page.keyboard.press(key)
            await self._page.wait_for_timeout(400)
        elif action == "press":
            await self._page.keyboard.press(key or "Enter")
            await self._page.wait_for_timeout(400)
        elif action == "scroll":
            await self._page.mouse.wheel(0, delta_y)
            await self._page.wait_for_timeout(300)
        elif action == "back":
            with contextlib.suppress(Exception):
                await self._page.go_back(wait_until="domcontentloaded", timeout=8000)
            await self._page.wait_for_timeout(350)
        elif action == "reload":
            with contextlib.suppress(Exception):
                await self._page.reload(wait_until="domcontentloaded", timeout=12000)
            await self._page.wait_for_timeout(450)

        await self.save_session_state()
        await self._log_step("human_inline", action, self._page.url, f"text_len={len(text or '')}")
        return await self.current_frame_payload()

    async def disconnect_service(self, service_id: str) -> dict[str, Any]:
        """إزالة علامة الربط للخدمة."""
        connected_file = self.profile_dir / "connected_services.json"
        if connected_file.is_file():
            with contextlib.suppress(Exception):
                data = json.loads(connected_file.read_text(encoding="utf-8"))
                data.pop(service_id, None)
                connected_file.write_text(
                    json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
                )
        return {"ok": True, "service_id": service_id}


browser_service = SanadBrowserService()
