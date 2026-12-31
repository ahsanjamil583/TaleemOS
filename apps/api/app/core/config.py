from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[4]


# Exactly what .env.example ships, so a real "your-school@gmail.com" still works.
PLACEHOLDER_VALUES = {
    "",
    "your-address@gmail.com",
    "your-16-character-app-password",
    "replace-with-a-long-random-secret",
    "your-anthropic-api-key",
    "your-groq-api-key",
    "your-nvidia-api-key",
}


class Settings(BaseSettings):
    """Application settings validated at startup. Missing secrets fail fast."""

    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        # A rejected value may be a secret; name the setting, never print it.
        hide_input_in_errors=True,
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
    # Optional local antivirus scanner boundary (e.g. ClamAV daemon). Never uploads files externally.
    malware_scanner_backend: Literal["none", "clamd"] = "none"
    malware_scan_required: bool = False
    clamd_host: str = "127.0.0.1"
    clamd_port: int = 3310
    external_delivery_enabled: bool = False
    sms_webhook_url: str | None = None
    whatsapp_webhook_url: str | None = None
    # Email over SMTP with STARTTLS. Sending is on once all three are set.
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_app_password: SecretStr | None = None
    smtp_from: str | None = None
    # Signs one-time codes at rest. Changing it invalidates outstanding codes.
    otp_hmac_secret: SecretStr | None = None
    # Base URL of the web app, used to build links inside outgoing messages.
    public_app_url: str = "http://localhost:5173"
    delivery_provider_token: str | None = None
    # Reads scanned registers with AI. Without a key no scan leaves this server.
    # Unset provider: Groq if it has a key, else Anthropic. NVIDIA must be named.
    ocr_provider: Literal["groq", "nvidia", "anthropic"] | None = None
    groq_api_key: SecretStr | None = None
    nvidia_api_key: SecretStr | None = None
    anthropic_api_key: SecretStr | None = None
    ocr_model: str | None = None
    ocr_max_upload_bytes: int = 20_971_520
    delivery_timeout_seconds: float = 10.0
    allow_test_mfa_fallback: bool = False
    # Two-step sign-in. Read `mfa_active`, which production cannot switch off.
    mfa_enforced: bool = True
    allow_dev_verification_codes: bool = False
    worker_stale_claim_seconds: int = 300
    cors_origins: str = "http://localhost:5173"

    @property
    def mfa_active(self) -> bool:
        return self.mfa_enforced or self.app_env.strip().lower() == "production"

    @field_validator("app_secret_key")
    @classmethod
    def validate_secret_key(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned or cleaned in {"changeme", "secret", "placeholder"}:
            raise ValueError("APP_SECRET_KEY must be set to a non-trivial secret")
        return cleaned

    @field_validator(
        "smtp_username",
        "smtp_app_password",
        "smtp_from",
        "otp_hmac_secret",
        "anthropic_api_key",
        "groq_api_key",
        "nvidia_api_key",
        "ocr_provider",
        "ocr_model",
        mode="before",
    )
    @classmethod
    def blank_or_placeholder_is_unset(cls, value: object) -> object:
        """Values copied unchanged from .env.example must not count as configured."""
        if isinstance(value, str) and value.strip() in PLACEHOLDER_VALUES:
            return None
        return value

    @field_validator("otp_hmac_secret")
    @classmethod
    def validate_otp_secret(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None and len(value.get_secret_value()) < 32:
            raise ValueError("OTP_HMAC_SECRET must be at least 32 characters")
        return value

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
