"""Typed application configuration loaded from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Gateway runtime settings sourced from environment variables."""

    model_config = SettingsConfigDict(
        env_prefix="PYLOSAI_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    env: Literal["development", "staging", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    host: str = "0.0.0.0"
    port: int = Field(default=8000, ge=1, le=65535)
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])
    require_auth: bool = False
    enable_guardrails: bool = True
    enable_cache: bool = True
    kill_switch_ai: bool = False
    sentry_dsn: SecretStr | None = None

    secret_key: SecretStr = Field(default=SecretStr("change-me-in-production"))
    database_url: str = "postgresql+asyncpg://pylosai:pylosai_dev_password@localhost:5432/pylosai"
    redis_url: str = "redis://localhost:6379/0"

    # Upstream providers (Phase 1)
    openai_api_key: SecretStr | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    anthropic_api_key: SecretStr | None = None
    anthropic_base_url: str = "https://api.anthropic.com/v1"
    gemini_api_key: SecretStr | None = None
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    groq_api_key: SecretStr | None = None
    groq_base_url: str = "https://api.groq.com/openai/v1"
    generic_base_url: str | None = None
    generic_api_key: SecretStr | None = None
    ollama_base_url: str = "http://localhost:11434"
    request_timeout_seconds: float = Field(default=60.0, gt=0.0, le=600.0)

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalize_log_level(cls, value: object) -> object:
        if isinstance(value, str):
            return value.upper()
        return value

    @field_validator("database_url")
    @classmethod
    def _validate_database_url(cls, value: str) -> str:
        if not value.startswith(("postgresql://", "postgresql+asyncpg://")):
            msg = "database_url must use a postgresql:// or postgresql+asyncpg:// scheme"
            raise ValueError(msg)
        return value

    @field_validator("redis_url")
    @classmethod
    def _validate_redis_url(cls, value: str) -> str:
        if not value.startswith(("redis://", "rediss://")):
            raise ValueError("redis_url must use a redis:// or rediss:// scheme")
        return value


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
