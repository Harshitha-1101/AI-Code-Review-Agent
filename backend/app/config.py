"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Runtime settings for CodeMind backend."""

    model_config = SettingsConfigDict(
        env_file=(str(BASE_DIR / ".env"), str(BASE_DIR.parent / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    groq_fallback_model: str = "qwen/qwen3-32b"
    groq_timeout_seconds: float = 45.0

    hindsight_api_key: str = ""
    hindsight_base_url: str = "https://api.hindsight.vectorize.io"
    hindsight_bank_id: str = "codemind-team"
    hindsight_timeout_seconds: float = 30.0

    database_url: str = f"sqlite:///{(BASE_DIR / 'codemind.db').as_posix()}"

    max_code_bytes: int = 100_000
    analysis_timeout_seconds: float = 20.0
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_groq_configured(self) -> bool:
        key = self.groq_api_key.strip()
        return bool(key) and not key.startswith("your_")

    @property
    def is_hindsight_configured(self) -> bool:
        key = self.hindsight_api_key.strip()
        if "localhost" in self.hindsight_base_url or "127.0.0.1" in self.hindsight_base_url:
            return True
        return bool(key) and not key.startswith("your_")


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
