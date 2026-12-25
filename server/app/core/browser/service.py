"""خدمة متصفح سند الخاص (Playwright Chromium المعزول بملف دائم منفصل).

المبادئ الأمنية والتشغيلية:
- ملف دائم منفصل تماماً عن متصفح المستخدم (`data/browser_profile`).
- يعتمد على شجرة الوصولية (Accessibility Snapshot) أولاً لتوفير الـ Tokens، ولقطة الشاشة عند الحاجة.
- بث مباشر للمتصفح + زر «استلام التحكم» لتسجيل الدخول ومسح QR وحل CAPTCHA بشرياً (لا يتجاوز CAPTCHA أبداً).
- قائمة مواقع مسموحة + حجب صارم للشبكة الداخلية (SSRF) + سجل تدقيق لكل خطوة.
- يدعم تسجيل خطوات المستخدم أثناء استلام التحكم لإعداد مهارة قابلة للمراجعة («علّمني بالمشاهدة»).
"""

import base64
import os
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.safety.sandbox import validate_outbound_url
from app.db.base import async_session_factory
from app.db.models import BrowserAuditStep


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
        self._context: Any = None
        self._page: Any = None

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
        """حفظ حالة تسجيل الدخول والكوكيز بشكل دائم لتبقى محفوظة بعد إعادة التشغيل (بما في ذلك Docker)."""
        if self._context is None:
            return False
        try:
            self.profile_dir.mkdir(parents=True, exist_ok=True)
            await self._context.storage_state(path=str(self.storage_state_path))
            return True
        except Exception:  # noqa: BLE001
            return False

    @property
    def is_running(self) -> bool:
        return self._page is not None

    async def _log_step(self, actor: str, action: str, url: str, detail: str = "") -> None:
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
        """تشغيل متصفح Chromium في الخلفية بملف دائم منفصل."""
        if self._page is not None:
            return {"running": True, "url": self._page.url}

        try:
            from playwright.async_api import async_playwright  # type: ignore[import-not-found]
        except ImportError as e:
            raise RuntimeError(
                "مكتبة Playwright غير مثبتة بعد. ثبّتها عبر: uv add playwright && playwright install chromium"
            ) from e

        self.profile_dir.mkdir(parents=True, exist_ok=True)
        self._playwright = await async_playwright().start()
        ws_endpoint = os.environ.get("BROWSER_WS_ENDPOINT", "").strip()
        if ws_endpoint:
            browser = await self._playwright.chromium.connect(ws_endpoint)
            ctx_kwargs: dict[str, Any] = {
                "viewport": {"width": 1280, "height": 800},
                "locale": "ar-SA",
                "user_agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                ),
            }
            if self.storage_state_path.is_file():
                ctx_kwargs["storage_state"] = str(self.storage_state_path)
            self._context = await browser.new_context(**ctx_kwargs)
        else:
            self._context = await self._playwright.chromium.launch_persistent_context(
                user_data_dir=str(self.profile_dir.resolve()),
                headless=True,
                viewport={"width": 1280, "height": 800},
                locale="ar-SA",
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                ),
            )
        self._page = (
            self._context.pages[0] if self._context.pages else await self._context.new_page()
        )

        # حجب طلبات الشبكة الداخلية على مستوى كل طلب داخل الصفحة (SSRF Defense-in-Depth)
        async def _route_guard(route: Any) -> None:
            ok, _ = validate_outbound_url(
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
        if self._context is not None:
            await self.save_session_state()
            await self._context.close()
            self._context = None
            self._page = None
        if self._playwright is not None:
            await self._playwright.stop()
            self._playwright = None

    async def navigate(self, url: str, actor: str = "agent") -> dict[str, Any]:
        """الانتقال إلى رابط بعد التحقق الصارم من القائمة المسموحة وحجب الشبكة الداخلية."""
        ok, reason = validate_outbound_url(
            url,
            allowlist=self.allowlist or None,
            allow_local_llm=False,
        )
        if not ok:
            await self._log_step(actor, "navigate_blocked", url, reason)
            raise PermissionError(reason)

        if self._page is None:
            await self.start()

        assert self._page is not None
        await self._page.goto(url, wait_until="domcontentloaded", timeout=25000)
        title = await self._page.title()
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
                await self._page.wait_for_timeout(3000)
            search = self._page.locator(
                'div[contenteditable="true"][data-tab="3"], div[role="textbox"]'
            ).first
            await search.click(timeout=10000)
            await self._page.keyboard.press("Control+A")
            await self._page.keyboard.type(recipient, delay=55)
            await self._page.wait_for_timeout(1200)
            await self._page.keyboard.press("Enter")
            await self._page.wait_for_timeout(900)
            msg_box = self._page.locator(
                'footer div[contenteditable="true"][data-tab="10"], footer div[contenteditable="true"]'
            ).first
            await msg_box.click(timeout=10000)
            await self._page.keyboard.type(message, delay=45)
            await self._page.wait_for_timeout(300)
            await self._page.keyboard.press("Enter")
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


browser_service = SanadBrowserService()
