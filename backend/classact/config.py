from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parents[2]

# (director lines, lesson pack, fast: lifeline phrase and answer judging) per provider.
MODEL_DEFAULTS: dict[str, tuple[str, str, str]] = {
    "groq": ("qwen/qwen3.8-27b", "openai/gpt-oss-120b", "qwen/qwen3.8-27b"),
    "anthropic": ("claude-sonnet-5-6", "claude-opus-5-6", "claude-haiku-5-5"),
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(_REPO_ROOT / ".env.local", Path(".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: str = "development"
    offline_mode: bool = Field(
        default=False, description="use classact.integrations.offline adapters; no keys"
    )
    log_level: str = "INFO"

    agora_app_id: str = ""
    agora_app_certificate: SecretStr = SecretStr("")
    agora_customer_id: str = ""
    agora_customer_secret: SecretStr = SecretStr("")
    agora_api_base: str = "https://api.agora.io/api/conversational-ai-agent/v2"
    agora_token_ttl_s: int = 3600

    # "groq" (free tier, open-weight models; default) or "anthropic" (Claude). See docs/decisions.md D9.
    llm_provider: Literal["groq", "anthropic"] = "groq"
    groq_api_key: SecretStr = SecretStr("")
    anthropic_api_key: SecretStr = SecretStr("")
    # "auto" uses Azure when AZURE_SPEECH_KEY is set (per-sound pronunciation scores), otherwise
    # Groq Whisper on the free GROQ_API_KEY (term clarity, no per-sound scores). See D10.
    speech_provider: Literal["auto", "azure", "groq"] = "auto"
    # Empty means the provider's default from MODEL_DEFAULTS.
    director_model: str = ""
    pack_model: str = ""
    fast_model: str = ""

    azure_speech_key: SecretStr = SecretStr("")
    azure_speech_region: str = "southeastasia"

    supabase_url: str = ""
    supabase_anon_key: SecretStr = SecretStr("")
    supabase_service_role_key: SecretStr = SecretStr("")
    supabase_jwt_secret: SecretStr = SecretStr("")

    # On Render, RENDER_EXTERNAL_URL is set automatically and is used when PUBLIC_API_BASE_URL isn't.
    public_api_base_url: str = Field(
        default="http://localhost:8000",
        validation_alias=AliasChoices("PUBLIC_API_BASE_URL", "RENDER_EXTERNAL_URL"),
    )
    llm_shared_secret: SecretStr = SecretStr("")
    cors_origins: str = "http://localhost:3000"

    demo_school_path: Path = _REPO_ROOT / "seed" / "demo_school.json"
    voice_mode: str = Field(default="single_agent_tts_switch", description="see docs/decisions.md")
    external_timeout_s: float = 20.0

    @model_validator(mode="after")
    def _fill_models(self) -> "Settings":
        director, pack, fast = MODEL_DEFAULTS[self.llm_provider]
        self.director_model = self.director_model or director
        self.pack_model = self.pack_model or pack
        self.fast_model = self.fast_model or fast
        return self

    @property
    def use_azure_speech(self) -> bool:
        if self.speech_provider == "auto":
            return bool(self.azure_speech_key.get_secret_value())
        return self.speech_provider == "azure"

    @property
    def llm_key(self) -> str:
        key = self.groq_api_key if self.llm_provider == "groq" else self.anthropic_api_key
        return key.get_secret_value()

    @property
    def cors_origin_list(self) -> list[str]:
        """Comma-separated origins; a bare host (as Render's fromService gives) means https://host."""
        origins = [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]
        return [o if "://" in o else f"https://{o}" for o in origins]


@lru_cache
def get_settings() -> Settings:
    return Settings()
