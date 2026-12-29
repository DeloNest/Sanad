"""وحدة تحويل الصوت إلى نص (STT Provider) مع دعم Docker Secrets وتجمع اتصالات HTTP."""

import io
import os
from pathlib import Path
from typing import Any

import httpx

from app.core.llm.profiles import load_models_config
from app.core.safety.logging_filter import logger


class STTProvider:
    """مزود تحويل الصوت إلى نص عبر واجهات متوافقة مع Whisper / OpenAI."""

    def __init__(self, config_path: str | Path | None = None) -> None:
        self.config_path = Path(config_path) if config_path is not None else None
        self.base_url = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        self.model = "whisper-1"
        self.api_key = ""
        self._client: httpx.AsyncClient | None = None
        self._load_config()

    def _resolve_key(self, key_env: str, direct_key: str | None = None) -> str:
        if direct_key:
            return direct_key.strip()
        if not key_env:
            return ""
        secret_path = Path(f"/run/secrets/{key_env.lower()}")
        if secret_path.is_file():
            val = secret_path.read_text(encoding="utf-8").strip()
            if val:
                return val
        return os.environ.get(key_env, "").strip()

    def _load_config(self) -> None:
        try:
            cfg = load_models_config(self.config_path)
            stt_conf = cfg.profiles.get("stt")
            if stt_conf and stt_conf.chain:
                entry = stt_conf.chain[0]
                if entry.base_url:
                    self.base_url = entry.base_url.rstrip("/")
                if entry.model:
                    self.model = entry.model
                self.api_key = self._resolve_key(entry.api_key_env, entry.api_key)
        except Exception as e:
            logger.warning("stt_config_load_failed", error=str(e))

    def reload(self) -> None:
        """إعادة تحميل إعدادات STT ديناميكياً من models.yaml (بأولوية /data/models.yaml)."""
        self.base_url = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        self.model = "whisper-1"
        self.api_key = ""
        self._load_config()

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(60.0, connect=10.0),
                limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
            )
        return self._client

    async def aclose(self) -> None:
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            self._client = None

    async def transcribe(
        self,
        audio_bytes: bytes,
        filename: str = "voice.m4a",
        lang_hint: str = "ar",
    ) -> dict[str, Any]:
        """تحويل التسجيل الصوتي إلى نص وتفريغه دون حفظ الملف الصوتي (Section 11.4)."""
        if not audio_bytes:
            return {"text": "", "duration": 0.0, "language": lang_hint}

        url = f"{self.base_url}/audio/transcriptions"
        headers = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        files = {
            "file": (filename, io.BytesIO(audio_bytes), "application/octet-stream"),
        }
        data = {
            "model": self.model,
            "language": lang_hint,
            "response_format": "json",
        }

        try:
            client = self._get_client()
            resp = await client.post(url, headers=headers, data=data, files=files)
            if resp.status_code == 200:
                res_json = resp.json()
                text = res_json.get("text", "").strip()
                logger.info(
                    "audio_transcription_success",
                    audio_bytes_len=len(audio_bytes),
                    model=self.model,
                )
                return {
                    "text": text,
                    "duration": res_json.get("duration"),
                    "language": lang_hint,
                }
            logger.error(
                "audio_transcription_http_error",
                status_code=resp.status_code,
                model=self.model,
            )
            raise RuntimeError(f"STT upstream error: {resp.status_code}")
        except Exception as e:
            logger.error("audio_transcription_failed", error=str(e), model=self.model)
            raise


stt_provider = STTProvider()
