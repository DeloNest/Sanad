"""نماذج إعدادات مزودي وملفات تعريف الذكاء الاصطناعي (Anthropic / OpenAI / Gemini / Ollama / Compat)."""

import os
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from app.config import settings


class ChainEntry(BaseModel):
    """مدخل في سلسلة النماذج والبدائل مع دعم المزودين المتعددين والتسعير."""

    provider: str = Field(
        default="openai_compat",
        description="نوع المزود: openai_compat | anthropic | gemini | ollama | cli_claude | cli_opencode | cli_gemini | cli_codex",
    )
    base_url: str = Field(..., description="عنوان نقطة النهاية")
    model: str = Field(..., description="معرف النموذج لدى المزود")
    api_key_env: str = Field(default="", description="اسم متغير البيئة أو Docker Secret لمفتاح API")
    api_key: str | None = Field(default=None, description="مفتاح API المباشر إن وُجد")
    timeout_s: int = Field(default=60, description="المهلة القصوى بالثواني")
    tier: str = Field(default="paid", description="تصنيف الحساب paid | free (R-19)")
    cost_per_1m_in: float | None = Field(default=None, description="تكلفة مليون توكن إدخال ($)")
    cost_per_1m_out: float | None = Field(default=None, description="تكلفة مليون توكن إخراج ($)")


class ProfileConfig(BaseModel):
    """ملف تعريف استخدام النموذج (reasoner, fast, sensitive_local, stt)."""

    chain: list[ChainEntry] = Field(default_factory=list)
    max_context_tokens: int = Field(default=128000)
    tools: bool = Field(default=False)
    cloud: bool = Field(default=True)
    enabled: bool = Field(default=True)
    provider: str | None = Field(default=None)


class PolicyConfig(BaseModel):
    """السياسات الأمنية وميزانية التكلفة للنماذج."""

    allow_cloud_for_sensitive: bool = Field(default=False)  # R-08
    forbid_free_tier: bool = Field(default=True)  # R-19
    daily_token_budget: int = Field(default=2_000_000)  # R-18
    daily_cost_limit_usd: float = Field(default=10.0)


class ModelsConfig(BaseModel):
    """الهيكل الكامل لملف models.yaml."""

    profiles: dict[str, ProfileConfig]
    policy: PolicyConfig = Field(default_factory=PolicyConfig)


def _default_base_url() -> str:
    return os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")


def _persistent_data_models_path() -> Path | None:
    """تحديد مسار models.yaml داخل مجلد البيانات الدائم القابل للكتابة (مثل /data/models.yaml في Docker)."""
    db_url = settings.database_url
    if ":///" in db_url:
        db_file = db_url.split(":///", 1)[1]
        if db_file and db_file != ":memory:":
            db_dir = Path(db_file).parent
            if db_dir.is_dir() and os.access(db_dir, os.W_OK):
                return db_dir / "models.yaml"
    data_dir = Path("/data")
    if data_dir.is_dir() and os.access(data_dir, os.W_OK):
        return data_dir / "models.yaml"
    return None


def load_models_config(config_path: Path | str | None = None) -> ModelsConfig:
    """قراءة وتحليل ملف models.yaml مع أولوية لمجلد البيانات الدائم (/data/models.yaml)."""
    if config_path is not None:
        path = Path(config_path)
    else:
        persistent = _persistent_data_models_path()
        if persistent is not None and persistent.is_file():
            path = persistent
        else:
            path = Path(settings.llm_profiles_file)
    if not path.is_file():
        default_url = _default_base_url()
        return ModelsConfig(
            profiles={
                "reasoner": ProfileConfig(
                    chain=[
                        ChainEntry(
                            provider="openai_compat",
                            base_url=default_url,
                            model=os.environ.get("LLM_REASONER_MODEL", "gpt-4o"),
                            api_key_env="LLM_KEY_A",
                        )
                    ],
                    tools=True,
                    cloud=True,
                ),
                "fast": ProfileConfig(
                    chain=[
                        ChainEntry(
                            provider="openai_compat",
                            base_url=default_url,
                            model=os.environ.get("LLM_FAST_MODEL", "gpt-4o-mini"),
                            api_key_env="LLM_KEY_A",
                        )
                    ],
                    tools=False,
                    cloud=True,
                ),
                "sensitive_local": ProfileConfig(
                    enabled=False,
                    chain=[
                        ChainEntry(
                            provider="ollama",
                            base_url=os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434/v1"),
                            model=os.environ.get("OLLAMA_MODEL", "qwen2.5:7b"),
                            api_key_env="",
                        )
                    ],
                    tools=True,
                    cloud=False,
                ),
            },
            policy=PolicyConfig(
                allow_cloud_for_sensitive=settings.allow_cloud_for_sensitive,
                daily_token_budget=settings.llm_daily_token_budget,
            ),
        )

    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return ModelsConfig.model_validate(data)


def save_models_config(config: ModelsConfig, config_path: Path | str | None = None) -> None:
    """حفظ وتحديث ملف models.yaml في المسار الدائم القابل للكتابة (متوافق مع Docker read_only)."""
    if config_path is not None:
        path = Path(config_path)
    else:
        default_path = Path(settings.llm_profiles_file)
        persistent = _persistent_data_models_path()
        # في حاويات Docker ذات النظام للقراءة فقط (read_only: true) نكتب في /data/models.yaml الدائم
        if persistent is not None and (
            not default_path.parent.exists() or not os.access(default_path.parent, os.W_OK)
        ):
            path = persistent
        else:
            path = persistent or default_path

    path.parent.mkdir(parents=True, exist_ok=True)
    data = config.model_dump(exclude_none=True)
    with open(path, "w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, sort_keys=False, allow_unicode=True)
