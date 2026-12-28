from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parents[2]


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

    anthropic_api_key: SecretStr = SecretStr("")
    director_model: str = "claude-sonnet-5-6"
    pack_model: str = "claude-opus-5-6"
    fast_model: str = "claude-haiku-5-5"

    azure_speech_key: SecretStr = SecretStr("")
    azure_speech_region: str = "southeastasia"

    supabase_url: str = ""
    supabase_anon_key: SecretStr = SecretStr("")
    supabase_service_role_key: SecretStr = SecretStr("")
    supabase_jwt_secret: SecretStr = SecretStr("")

    public_api_base_url: str = "http://localhost:8000"
    llm_shared_secret: SecretStr = SecretStr("")
    cors_origins: str = "http://localhost:3000"

    demo_school_path: Path = _REPO_ROOT / "seed" / "demo_school.json"
    voice_mode: str = Field(default="single_agent_tts_switch", description="see docs/decisions.md")
    external_timeout_s: float = 20.0

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
