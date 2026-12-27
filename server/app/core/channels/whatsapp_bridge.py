"""مدير جسر واتساب المباشر (Baileys v7) وواجهة WhatsApp Cloud API الرسمية.

المبادئ:
- لا يستخدم متصفح Chromium نهائياً: اتصال بروتوكول WebSocket مباشر (~50MB RAM فقط).
- لا يعمل في الخلفية إلا عند تفعيل المستخدم للقناة.
- يحفظ حالة المصادقة داخل `/data/whatsapp_auth` لتبقى الجلسة مستمرة بعد التحديثات وإعادة التشغيل.
- محمي بمفتاح `X-Bridge-Secret` عشوائي وعلى `127.0.0.1` فقط.
- يدعم سياسة الرسائل الخاصة (`allowlist` | `open` | `disabled`) وقائمة الأرقام المسموح لها، مع فرض الموافقة البشرية (HITL) على كل رسالة صادرة.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.safety.logging_filter import logger
from app.core.safety.redactor import classify_and_redact
from app.core.safety.sandbox import SecretVault
from app.core.text.normalize_ar import normalize_ar
from app.db.models import Event, Setting

WHATSAPP_DIRECT_CONFIG_KEY = "channel_whatsapp_direct"


def default_whatsapp_config() -> dict[str, Any]:
    return {
        "enabled": False,
        "mode": "bridge",  # bridge | cloud_api
        "dm_policy": "allowlist",  # allowlist | open | disabled
        "allowed_users": [],
        "cloud_phone_number_id": "",
        "cloud_graph_version": "v21.0",
        "cloud_app_id": "",
        "tos_warning_accepted": False,
        "bulk_send_forbidden": True,
        "hitl_required": True,
    }


def normalize_phone_digits(raw: str) -> str:
    digits = "".join(ch for ch in str(raw or "") if ch.isdigit())
    if digits.startswith("00"):
        digits = digits[2:]
    if len(digits) == 10 and digits.startswith("05"):
        digits = "966" + digits[1:]
    return digits


async def load_whatsapp_config(session: AsyncSession) -> dict[str, Any]:
    res = await session.execute(select(Setting).where(Setting.key == WHATSAPP_DIRECT_CONFIG_KEY))
    row = res.scalar_one_or_none()
    base = default_whatsapp_config()
    if row and row.value_json:
        try:
            saved = json.loads(row.value_json)
            if isinstance(saved, dict):
                base.update(saved)
        except Exception:  # noqa: BLE001
            pass
    return base


async def save_whatsapp_config(session: AsyncSession, cfg: dict[str, Any]) -> dict[str, Any]:
    now_iso = datetime.now(UTC).isoformat()
    merged = default_whatsapp_config()
    merged.update(cfg)
    merged["updated_at"] = now_iso
    merged["bulk_send_forbidden"] = True
    merged["hitl_required"] = True

    res = await session.execute(select(Setting).where(Setting.key == WHATSAPP_DIRECT_CONFIG_KEY))
    row = res.scalar_one_or_none()
    raw = json.dumps(merged, ensure_ascii=False)
    if row:
        row.value_json = raw
        row.updated_at = now_iso
    else:
        session.add(Setting(key=WHATSAPP_DIRECT_CONFIG_KEY, value_json=raw, updated_at=now_iso))
    await session.flush()
    return merged


def is_sender_allowed(phone: str, jid: str, cfg: dict[str, Any]) -> bool:
    """تطبيق سياسة الرسائل الخاصة (DM policy) المستوحاة من معايير العزل الأمني."""
    policy = str(cfg.get("dm_policy", "allowlist")).strip().lower()
    if policy == "disabled":
        return False
    if policy == "open":
        return True
    allowed_raw = cfg.get("allowed_users") or []
    if not allowed_raw:
        # إذا لم يضف المستخدم أرقاماً في allowlist بعد، نقبل الرسائل الواردة للعرض فقط (بدون رد آلي)
        return True
    p_norm = normalize_phone_digits(phone)
    jid_low = (jid or "").strip().lower()
    for item in allowed_raw:
        s = str(item or "").strip()
        if not s:
            continue
        if s.lower() == jid_low:
            return True
        a_norm = normalize_phone_digits(s)
        if a_norm and p_norm and (p_norm == a_norm or p_norm.endswith(a_norm[-9:])):
            return True
    return False


class WhatsAppBridgeManager:
    """مشرف عملية جسر واتساب الخفيفة (Node.js + Baileys v7) وعميل HTTP المحلي الخاص بها."""

    def __init__(self) -> None:
        self._proc: subprocess.Popen[bytes] | None = None
        self._lock = asyncio.Lock()
        self.port = int(os.environ.get("SANAD_WA_PORT", "8787"))
        self.external_url = os.environ.get("WHATSAPP_BRIDGE_URL", "").strip().rstrip("/")
        self.bridge_secret = os.environ.get("SANAD_WA_SECRET", "").strip() or secrets.token_hex(24)
        self._last_start_error: str | None = None

    @property
    def base_url(self) -> str:
        if self.external_url:
            return self.external_url
        return f"http://127.0.0.1:{self.port}"

    def _headers(self) -> dict[str, str]:
        return {"X-Bridge-Secret": self.bridge_secret}

    @staticmethod
    def resolve_auth_dir() -> Path:
        env_dir = os.environ.get("SANAD_WA_AUTH_DIR", "").strip()
        if env_dir:
            return Path(env_dir)
        data_dir = Path("/data")
        if data_dir.is_dir() and os.access(data_dir, os.W_OK):
            return data_dir / "whatsapp_auth"
        return Path("data/whatsapp_auth").resolve()

    @staticmethod
    def resolve_bridge_script() -> Path | None:
        env_dir = os.environ.get("SANAD_WA_BRIDGE_DIR", "").strip()
        candidates: list[Path] = []
        if env_dir:
            candidates.append(Path(env_dir) / "server.mjs")
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(Path(meipass) / "bridge" / "whatsapp" / "server.mjs")
        candidates.extend(
            [
                Path("/app/bridge/whatsapp/server.mjs"),
                Path(__file__).resolve().parents[4] / "bridge" / "whatsapp" / "server.mjs",
                Path.cwd() / "bridge" / "whatsapp" / "server.mjs",
                Path.cwd().parent / "bridge" / "whatsapp" / "server.mjs",
            ]
        )
        for p in candidates:
            if p.is_file():
                return p
        return None

    @staticmethod
    def resolve_node_binary() -> str | None:
        env_node = os.environ.get("SANAD_NODE_BIN", "").strip()
        if env_node and Path(env_node).is_file():
            return env_node
        found = shutil.which("node")
        if found:
            return found
        for fallback in ("/usr/local/bin/node", "/usr/bin/node"):
            if Path(fallback).is_file():
                return fallback
        return None

    def get_environment_info(self) -> dict[str, Any]:
        node_bin = self.resolve_node_binary()
        script = self.resolve_bridge_script()
        has_modules = bool(script and (script.parent / "node_modules").is_dir())
        auth_dir = self.resolve_auth_dir()
        has_creds = (auth_dir / "creds.json").is_file()
        return {
            "node_available": bool(node_bin),
            "bridge_script_found": bool(script),
            "bridge_deps_installed": has_modules,
            "external_bridge": bool(self.external_url),
            "has_saved_session": has_creds,
            "auth_dir": str(auth_dir),
            "last_start_error": self._last_start_error,
        }

    def is_process_alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    async def _is_healthy(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                r = await client.get(f"{self.base_url}/health")
                return r.status_code == 200
        except Exception:  # noqa: BLE001
            return False

    async def ensure_running(self) -> bool:
        """التأكد من أن جسر واتساب يعمل ومستجيب، وتشغيله تلقائياً عند الحاجة."""
        if await self._is_healthy():
            return True

        if self.external_url:
            self._last_start_error = f"جسر واتساب الخارجي ({self.external_url}) غير مستجيب حالياً."
            return False

        async with self._lock:
            if await self._is_healthy():
                return True

            node_bin = self.resolve_node_binary()
            if not node_bin:
                self._last_start_error = (
                    "بيئة Node.js غير متوفرة على هذا الجهاز لتشغيل جسر واتساب المباشر."
                )
                return False

            script = self.resolve_bridge_script()
            if not script:
                self._last_start_error = "ملفات جسر واتساب (bridge/whatsapp/server.mjs) غير موجودة."
                return False

            if not (script.parent / "node_modules").is_dir():
                self._last_start_error = (
                    "حزم جسر واتساب غير مثبتة بعد (نفّذ npm install داخل bridge/whatsapp)."
                )
                return False

            if self._proc is not None and self._proc.poll() is not None:
                self._proc = None

            auth_dir = self.resolve_auth_dir()
            auth_dir.mkdir(parents=True, exist_ok=True)
            server_port = os.environ.get("PORT") or os.environ.get("SANAD_INTERNAL_PORT") or "8000"

            env = dict(os.environ)
            env["SANAD_WA_HOST"] = "127.0.0.1"
            env["SANAD_WA_PORT"] = str(self.port)
            env["SANAD_WA_SECRET"] = self.bridge_secret
            env["SANAD_WA_AUTH_DIR"] = str(auth_dir)
            env["SANAD_WA_WEBHOOK_URL"] = (
                f"http://127.0.0.1:{server_port}/v1/channels/whatsapp/webhook-bridge"
            )

            kwargs: dict[str, Any] = {
                "cwd": str(script.parent),
                "env": env,
                "stdout": subprocess.DEVNULL,
                "stderr": subprocess.PIPE,
            }
            if sys.platform == "win32":
                kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)

            try:
                self._proc = subprocess.Popen([node_bin, str(script)], **kwargs)
                self._last_start_error = None
            except Exception as exc:  # noqa: BLE001
                self._last_start_error = f"تعذر تشغيل عملية جسر واتساب: {exc}"
                return False

            # انتظار جاهزية منفذ HTTP المحلي (حتى 10 ثوانٍ)
            for _ in range(40):
                if await self._is_healthy():
                    logger.info("whatsapp_bridge_started", port=self.port)
                    return True
                if self._proc.poll() is not None:
                    err_txt = ""
                    if self._proc.stderr:
                        with contextlib.suppress(Exception):
                            err_txt = self._proc.stderr.read().decode("utf-8", errors="ignore")[
                                :400
                            ]
                    self._last_start_error = f"توقفت عملية جسر واتساب فور تشغيلها: {err_txt or 'exit ' + str(self._proc.returncode)}"
                    self._proc = None
                    return False
                await asyncio.sleep(0.25)

            self._last_start_error = "انتهت مهلة انتظار تشغيل جسر واتساب."
            return False

    async def stop_process(self) -> None:
        async with self._lock:
            if self._proc is not None:
                with contextlib.suppress(Exception):
                    self._proc.terminate()
                    self._proc.wait(timeout=4)
                with contextlib.suppress(Exception):
                    if self._proc.poll() is None:
                        self._proc.kill()
                self._proc = None

    async def get_status(self, auto_start: bool = False) -> dict[str, Any]:
        env_info = self.get_environment_info()
        healthy = await self._is_healthy()
        if not healthy and auto_start:
            healthy = await self.ensure_running()
        if not healthy:
            return {
                "ok": True,
                "bridge_running": False,
                "state": "disconnected",
                "connected": False,
                "qr_data_url": None,
                "self": None,
                "chats_count": 0,
                "last_error": self._last_start_error,
                **env_info,
            }
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                r = await client.get(f"{self.base_url}/status", headers=self._headers())
                data = r.json()
                return {
                    "ok": True,
                    "bridge_running": True,
                    **data,
                    **env_info,
                }
        except Exception as exc:  # noqa: BLE001
            return {
                "ok": False,
                "bridge_running": False,
                "state": "disconnected",
                "connected": False,
                "last_error": str(exc),
                **env_info,
            }

    async def connect(self) -> dict[str, Any]:
        ok = await self.ensure_running()
        if not ok:
            raise RuntimeError(
                self._last_start_error or "تعذر تشغيل جسر واتساب المباشر على الخادم."
            )
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.post(f"{self.base_url}/connect", headers=self._headers())
            data = r.json()
            if r.status_code >= 400:
                raise RuntimeError(data.get("error") or f"HTTP {r.status_code}")
            # منح Baileys ثانية لتوليد أول QR إن لم يكن مسجلاً
            await asyncio.sleep(1.0)
            return await self.get_status(auto_start=False)

    async def disconnect(self) -> dict[str, Any]:
        if await self._is_healthy():
            with contextlib.suppress(Exception):
                async with httpx.AsyncClient(timeout=6.0) as client:
                    await client.post(f"{self.base_url}/disconnect", headers=self._headers())
        return await self.get_status(auto_start=False)

    async def logout(self) -> dict[str, Any]:
        if await self._is_healthy():
            with contextlib.suppress(Exception):
                async with httpx.AsyncClient(timeout=8.0) as client:
                    await client.post(f"{self.base_url}/logout", headers=self._headers())
        else:
            auth_dir = self.resolve_auth_dir()
            if auth_dir.is_dir():
                shutil.rmtree(auth_dir, ignore_errors=True)
        return await self.get_status(auto_start=False)

    async def list_chats(self, query: str = "", limit: int = 25) -> dict[str, Any]:
        if not await self.ensure_running():
            raise RuntimeError(self._last_start_error or "جسر واتساب غير مشغّل حالياً.")
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.get(
                f"{self.base_url}/chats",
                params={"query": query, "limit": limit},
                headers=self._headers(),
            )
            data = r.json()
            if r.status_code >= 400:
                raise RuntimeError(data.get("error") or f"HTTP {r.status_code}")
            return dict(data)

    async def get_messages(self, recipient: str = "", limit: int = 20) -> dict[str, Any]:
        if not await self.ensure_running():
            raise RuntimeError(self._last_start_error or "جسر واتساب غير مشغّل حالياً.")
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.get(
                f"{self.base_url}/messages",
                params={"recipient": recipient, "limit": limit},
                headers=self._headers(),
            )
            data = r.json()
            if r.status_code >= 400:
                raise RuntimeError(data.get("error") or f"HTTP {r.status_code}")
            return dict(data)

    async def send_via_bridge(self, recipient: str, text_body: str) -> dict[str, Any]:
        if not await self.ensure_running():
            raise RuntimeError(self._last_start_error or "جسر واتساب غير مشغّل حالياً.")
        async with httpx.AsyncClient(timeout=20.0) as client:
            r = await client.post(
                f"{self.base_url}/send",
                json={"recipient": recipient, "text": text_body},
                headers=self._headers(),
            )
            data = r.json()
            if r.status_code >= 400 or not data.get("ok"):
                raise RuntimeError(data.get("error") or f"فشل إرسال واتساب ({r.status_code})")
            return dict(data)

    async def send_via_cloud_api(
        self,
        session: AsyncSession,
        cfg: dict[str, Any],
        recipient: str,
        text_body: str,
    ) -> dict[str, Any]:
        """إرسال رسمي عبر Meta WhatsApp Cloud API عند تهيئته."""
        token = await SecretVault.resolve_for_executor(session, "whatsapp_cloud_access_token")
        phone_id = str(cfg.get("cloud_phone_number_id") or "").strip()
        version = str(cfg.get("cloud_graph_version") or "v21.0").strip()
        if not token or not phone_id:
            raise RuntimeError(
                "إعدادات WhatsApp Cloud API غير مكتملة (يلزم Access Token و Phone Number ID)."
            )
        to_digits = normalize_phone_digits(recipient)
        if len(to_digits) < 8:
            raise RuntimeError(
                f"WhatsApp Cloud API يتطلب رقم جوال بصيغة دولية صالحة (المستلم الحالي: {recipient})."
            )
        url = f"https://graph.facebook.com/{version}/{phone_id}/messages"
        async with httpx.AsyncClient(timeout=20.0) as client:
            r = await client.post(
                url,
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                json={
                    "messaging_product": "whatsapp",
                    "to": to_digits,
                    "type": "text",
                    "text": {"body": text_body},
                },
            )
            data = r.json()
            if r.status_code >= 400:
                err_msg = (data.get("error") or {}).get("message") or f"HTTP {r.status_code}"
                raise RuntimeError(f"خطأ من WhatsApp Cloud API: {err_msg}")
            msg_id = None
            msgs = data.get("messages")
            if isinstance(msgs, list) and msgs and isinstance(msgs[0], dict):
                msg_id = msgs[0].get("id")
            return {
                "ok": True,
                "provider": "whatsapp_cloud_api",
                "recipient_name": to_digits,
                "message_id": msg_id,
            }

    async def send_message(
        self,
        session: AsyncSession,
        recipient: str,
        text_body: str,
    ) -> dict[str, Any]:
        """إرسال رسالة واتساب معتمدة بشرياً (HITL) عبر الجسر المباشر أو Cloud API الرسمي."""
        cfg = await load_whatsapp_config(session)
        mode = str(cfg.get("mode", "bridge")).strip().lower()
        if mode == "cloud_api":
            return await self.send_via_cloud_api(session, cfg, recipient, text_body)
        res = await self.send_via_bridge(recipient, text_body)
        res["provider"] = "whatsapp_bridge"
        return res

    async def ingest_incoming_message(
        self,
        session: AsyncSession,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        """تخزين رسالة واتساب الواردة في صندوق الوارد (events + FTS5) بعد حجب الأسرار R-09."""
        cfg = await load_whatsapp_config(session)
        if not cfg.get("enabled"):
            return {"handled": "ignored_disabled"}

        jid = str(payload.get("jid") or "").strip()
        phone = str(payload.get("phone") or "").strip()
        is_group = bool(payload.get("is_group", False))
        if not is_group and not is_sender_allowed(phone, jid, cfg):
            return {"handled": "ignored_by_dm_policy"}

        raw_text = str(payload.get("text") or "").strip()
        if not raw_text:
            return {"handled": "ignored_empty"}

        ext_id = f"wa_br:{payload.get('id') or uuid.uuid4().hex[:12]}"
        dup = await session.scalar(
            select(Event.id).where(Event.source == "notification", Event.external_id == ext_id)
        )
        if dup:
            return {"handled": "duplicate", "event_id": dup}

        redaction = classify_and_redact(raw_text)
        stored_content = None if not redaction.should_store_content else redaction.redacted_text
        content_norm = normalize_ar(stored_content or "")
        sender_name = str(payload.get("sender_name") or phone or jid)[:160]
        chat_name = str(payload.get("chat_name") or sender_name)[:160]
        sender_norm = normalize_ar(sender_name)
        title_norm = normalize_ar(chat_name)

        now_iso = datetime.now(UTC).isoformat()
        ts_val = payload.get("ts")
        if isinstance(ts_val, (int, float)) and ts_val > 0:
            occurred_iso = datetime.fromtimestamp(float(ts_val), tz=UTC).isoformat()
        else:
            occurred_iso = now_iso

        ev_id = f"evt_wa_{uuid.uuid4().hex[:14]}"
        ev = Event(
            id=ev_id,
            device_id=None,
            source="notification",
            app_package="com.whatsapp.bridge",
            external_id=ext_id,
            thread_key=f"wa_bridge:{jid}",
            sender_name=sender_name,
            is_group=1 if is_group else 0,
            context_title=chat_name if is_group else None,
            content=stored_content,
            content_norm=content_norm,
            sensitivity=redaction.classification,
            reply_capable=1,
            occurred_at=occurred_iso,
            received_at=now_iso,
        )
        session.add(ev)
        await session.flush()

        with contextlib.suppress(Exception):
            res_rowid = await session.execute(
                text("SELECT rowid FROM events WHERE id = :id"),
                {"id": ev_id},
            )
            rowid = res_rowid.scalar_one()
            await session.execute(
                text(
                    "INSERT INTO events_fts(rowid, content_norm, sender_norm, title_norm) "
                    "VALUES (:rowid, :content_norm, :sender_norm, :title_norm)"
                ),
                {
                    "rowid": rowid,
                    "content_norm": content_norm,
                    "sender_norm": sender_norm,
                    "title_norm": title_norm,
                },
            )

        await session.commit()
        return {"handled": "ingested", "event_id": ev_id}

    async def auto_start_if_enabled(self) -> None:
        """تشغيل الجسر تلقائياً عند إقلاع الخادم فقط إذا كان مفعّلاً من قِبل المستخدم."""
        from app.db.base import async_session_factory

        with contextlib.suppress(Exception):
            async with async_session_factory() as session:
                cfg = await load_whatsapp_config(session)
            if cfg.get("enabled") and cfg.get("mode", "bridge") == "bridge":
                await self.ensure_running()


whatsapp_bridge = WhatsAppBridgeManager()
