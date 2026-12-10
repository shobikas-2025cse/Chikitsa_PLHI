"""Application settings loaded strictly from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Validated runtime configuration for Chikitsa backend."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["development", "test", "staging", "production"] = "development"
    log_level: str = "INFO"
    port: int = 8080
    environment_region: str = "asia-south1"

    allowed_origins: str = "http://localhost:5173"

    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    supabase_jwt_secret: str = ""
    supabase_storage_bucket: str = "health-documents"
    signed_url_ttl_seconds: int = Field(default=120, ge=30, le=300)

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_paid_tier_confirmed: bool = False
    gemini_timeout_seconds: float = Field(default=30.0, ge=5.0, le=120.0)
    gemini_max_retries: int = Field(default=2, ge=0, le=5)

    max_upload_bytes: int = Field(default=10 * 1024 * 1024, ge=1024, le=20 * 1024 * 1024)
    rate_limit_upload_per_minute: int = Field(default=5, ge=1, le=200)
    rate_limit_auth_per_minute: int = Field(default=10, ge=1, le=200)
    rate_limit_api_per_minute: int = Field(default=60, ge=5, le=2000)
    rate_limit_symptoms_write_per_minute: int = Field(default=30, ge=1, le=500)
    rate_limit_brief_generate_per_minute: int = Field(default=5, ge=1, le=60)
    rate_limit_location_events_per_minute: int = Field(default=60, ge=5, le=600)
    daily_ai_quota_per_user: int = Field(default=20, ge=1, le=500)

    default_timezone: str = "Asia/Kolkata"
    emergency_helpline_number: str = "112"
    symptoms_ai_organise_enabled: bool = False

    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_subject: str = "mailto:support@chikitsa.in"
    geofence_max_accuracy_meters: float = Field(default=150.0, ge=10.0, le=1000.0)
    geofence_max_position_age_seconds: int = Field(default=120, ge=10, le=600)
    geofence_default_cooldown_minutes: int = Field(default=180, ge=15, le=1440)
    overpass_api_url: str = "https://overpass-api.de/api/interpreter"
    overpass_cache_ttl_seconds: int = Field(default=60, ge=10, le=600)

    sentry_dsn: str = ""
    sentry_traces_sample_rate: float = Field(default=0.05, ge=0.0, le=1.0)

    @field_validator("allowed_origins")
    @classmethod
    def validate_origins(cls, value: str) -> str:
        """Ensure origins string is non-empty."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("ALLOWED_ORIGINS cannot be empty")
        return cleaned

    @property
    def cors_origins_list(self) -> list[str]:
        """Return parsed CORS origins and forbid wildcards in staging/production."""
        origins = [o.strip().rstrip("/") for o in self.allowed_origins.split(",") if o.strip()]
        if self.app_env in {"staging", "production"} and any("*" in o for o in origins):
            raise ValueError("Wildcard CORS origins are forbidden in staging and production")
        return origins


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
