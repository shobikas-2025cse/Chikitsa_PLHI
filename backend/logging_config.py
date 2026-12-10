"""Structured JSON logging and Sentry initialization with strict PHI/PII scrubbing."""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

import sentry_sdk
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.types import Event, Hint

REDACTED = "[REDACTED]"
SENSITIVE_KEYS = frozenset(
    {
        "authorization",
        "cookie",
        "set-cookie",
        "apikey",
        "api_key",
        "gemini_api_key",
        "supabase_service_role_key",
        "supabase_jwt_secret",
        "password",
        "token",
        "raw_token",
        "signed_url",
        "patient_name",
        "full_name",
        "display_name",
        "phone",
        "email",
        "diagnosis",
        "medications",
        "medication",
        "raw_extracted_json",
        "verified_json",
        "summary_text",
        "health_content",
        "file_bytes",
        "symptom_name",
        "description",
        "notes",
        "free_text",
        "raw_text",
        "safety_notice",
        "q",
        "generated_content",
        "patient_consultation_notes",
        "source_record_references",
        "medical_history",
        "allergies",
        "lab_results",
        "latitude",
        "longitude",
        "endpoint",
        "p256dh",
        "auth_secret",
        "address",
    }
)

_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE)
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def scrub_value(key: str, value: Any) -> Any:
    """Redact sensitive keys and bearer/email patterns recursively."""
    lowered = key.lower()
    if lowered in SENSITIVE_KEYS:
        return REDACTED
    if isinstance(value, dict):
        return {k: scrub_value(str(k), v) for k, v in value.items()}
    if isinstance(value, list):
        return [scrub_value(key, item) for item in value]
    if isinstance(value, str):
        masked = _BEARER_RE.sub(r"\1[REDACTED]", value)
        masked = _EMAIL_RE.sub("[REDACTED_EMAIL]", masked)
        return masked
    return value


class JsonFormatter(logging.Formatter):
    """Emit structured JSON log lines safe for Cloud Logging."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": scrub_value("message", record.getMessage()),
        }
        extra_fields = getattr(record, "extra_fields", None)
        if isinstance(extra_fields, dict):
            payload["context"] = scrub_value("context", extra_fields)
        if record.exc_info:
            payload["error_type"] = record.exc_info[0].__name__ if record.exc_info[0] else "Error"
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO") -> None:
    """Configure root logger to emit JSON without sensitive data."""
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root.handlers = [handler]


def _sentry_before_send(event: Event, _hint: Hint) -> Event | None:
    """Strip headers, user PII, and health payloads before sending to Sentry."""
    request = event.get("request")
    if isinstance(request, dict):
        request.pop("cookies", None)
        request.pop("data", None)
        headers = request.get("headers")
        if isinstance(headers, dict):
            request["headers"] = {
                k: REDACTED if k.lower() in {"authorization", "cookie", "x-api-key"} else v
                for k, v in headers.items()
            }
    user = event.get("user")
    if isinstance(user, dict):
        event["user"] = {"id": user.get("id")}
    extra = event.get("extra")
    if isinstance(extra, dict):
        event["extra"] = scrub_value("extra", extra)
    return event


def configure_sentry(dsn: str, environment: str, traces_sample_rate: float) -> None:
    """Initialize Sentry only when DSN is configured, with PII collection disabled."""
    if not dsn.strip():
        return
    sentry_sdk.init(
        dsn=dsn.strip(),
        environment=environment,
        data_collection={"user_info": False, "http_bodies": []},
        traces_sample_rate=traces_sample_rate,
        integrations=[FastApiIntegration()],
        before_send=_sentry_before_send,
    )
