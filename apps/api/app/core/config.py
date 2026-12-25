from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[4]


class Settings(BaseSettings):
    """Application settings validated at startup. Missing secrets fail fast."""

    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "TaleemOS"
    app_env: str = "development"
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    app_secret_key: Annotated[str, Field(min_length=16)]
    database_url: Annotated[str, Field(min_length=1)]
    runtime_database_url: str | None = None
    enforce_runtime_role: bool = True
    cookie_secure: bool = False
    session_ttl_minutes: int = 480
    local_storage_root: str = "./storage"
    max_upload_bytes: int = 5_242_880
    external_delivery_enabled: bool = False
    sms_webhook_url: str | None = None
    whatsapp_webhook_url: str | None = None
    delivery_provider_token: str | None = None
    delivery_timeout_seconds: float = 10.0
    allow_test_mfa_fallback: bool = False
    allow_dev_verification_codes: bool = False
    worker_stale_claim_seconds: int = 300
    cors_origins: str = "http://localhost:5173"

    @field_validator("app_secret_key")
    @classmethod
    def validate_secret_key(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned or cleaned in {"changeme", "secret", "placeholder"}:
            raise ValueError("APP_SECRET_KEY must be set to a non-trivial secret")
        return cleaned

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned.startswith("postgresql"):
            raise ValueError("DATABASE_URL must be a PostgreSQL connection URL")
        return cleaned

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
