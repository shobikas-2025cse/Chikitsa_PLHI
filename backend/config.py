from functools import lru_cache
from ipaddress import ip_address
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    supabase_url: str
    supabase_anon_key: str
    doctor_share_service_role_key: SecretStr | None = Field(default=None, repr=False)
    gemini_api_key: SecretStr | None = Field(default=None, repr=False)
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_timeout_seconds: float = Field(default=30.0, gt=0)
    app_environment: Literal["development", "production"] = "development"
    cors_allowed_origins: str
    api_v1_prefix: str = "/api/v1"
    app_name: str = "Chikitsa API"

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parent / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("gemini_api_key")
    @classmethod
    def normalize_gemini_api_key(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        cleaned = value.get_secret_value().strip()
        return SecretStr(cleaned) if cleaned else None

    @field_validator("gemini_model")
    @classmethod
    def validate_gemini_model(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("GEMINI_MODEL must not be empty")
        return cleaned

    @field_validator("supabase_url")
    @classmethod
    def validate_supabase_url(cls, value: str) -> str:
        value = value.rstrip("/")
        if not value.startswith(("https://", "http://")):
            raise ValueError("SUPABASE_URL must be an HTTP(S) URL")
        return value

    @field_validator("cors_allowed_origins")
    @classmethod
    def validate_cors_allowed_origins(cls, value: str) -> str:
        origins = [origin.strip().rstrip("/") for origin in value.split(",")]
        if not origins or any(not origin or origin == "*" for origin in origins):
            raise ValueError("CORS_ALLOWED_ORIGINS must list explicit origins")
        for origin in origins:
            parsed = urlsplit(origin)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or parsed.username
                or parsed.password
                or parsed.path
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError(f"Invalid CORS origin: {origin}")
            try:
                parsed.port
            except ValueError as exc:
                raise ValueError(f"Invalid CORS origin: {origin}") from exc
        if len(set(origins)) != len(origins):
            raise ValueError("CORS_ALLOWED_ORIGINS must not contain duplicates")
        return ",".join(origins)

    @model_validator(mode="after")
    def validate_production_origins(self) -> "Settings":
        if self.app_environment == "production":
            for origin in self.cors_origins:
                parsed = urlsplit(origin)
                hostname = parsed.hostname or ""
                try:
                    loopback_host = ip_address(hostname).is_loopback
                except ValueError:
                    loopback_host = hostname == "localhost" or hostname.endswith(".localhost")
                if parsed.scheme != "https" or loopback_host:
                    raise ValueError("Production CORS origins must be explicit HTTPS frontend origins")
        return self

    @property
    def cors_origins(self) -> list[str]:
        return self.cors_allowed_origins.split(",")


@lru_cache
def get_settings() -> Settings:
    return Settings()
