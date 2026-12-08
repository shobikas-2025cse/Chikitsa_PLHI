"""Backend-only Gemini extraction client with timeouts, retries, and safe failure handling."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
from typing import Any

import httpx

from backend.config import Settings

logger = logging.getLogger(__name__)

_EXTRACTION_PROMPT = (
    "Extract structured medical document fields as strict JSON with keys: "
    "document_category (prescription|lab_report|bill|discharge_summary|other), "
    "document_date (YYYY-MM-DD or null), title (short string), "
    "medications (list of {name, dose, frequency}), "
    "metrics (object with optional numeric fields hba1c_percent, "
    "fasting_glucose_mg_dl, systolic_bp_mmhg, diastolic_bp_mmhg), "
    "notes (string). Do not include diagnostic advice."
)


class AIServiceUnavailableError(Exception):
    """Raised when Gemini fails after retries or is unconfigured."""

    def __init__(self, code: str, user_message: str) -> None:
        super().__init__(user_message)
        self.code = code
        self.user_message = user_message


class GeminiExtractor:
    """Calls Gemini REST API strictly from the backend with timeouts and backoff."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def extract_document(self, *, file_bytes: bytes, mime_type: str) -> dict[str, Any]:
        """Send document bytes to Gemini with retries and return parsed structured JSON."""
        if not self._settings.gemini_api_key.strip():
            raise AIServiceUnavailableError(
                code="AI_NOT_CONFIGURED",
                user_message="Document extraction service is temporarily unavailable.",
            )

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self._settings.gemini_model}:generateContent"
        )
        encoded = base64.b64encode(file_bytes).decode("ascii")
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": _EXTRACTION_PROMPT},
                        {"inline_data": {"mime_type": mime_type, "data": encoded}},
                    ]
                }
            ],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
            },
        }
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self._settings.gemini_api_key,
        }

        last_exc: Exception | None = None
        attempts = self._settings.gemini_max_retries + 1
        for attempt in range(attempts):
            try:
                async with httpx.AsyncClient(timeout=self._settings.gemini_timeout_seconds) as client:
                    response = await client.post(url, headers=headers, json=payload)
                if response.status_code in {429, 502, 503, 504}:
                    raise httpx.HTTPStatusError(
                        f"Transient AI status {response.status_code}",
                        request=response.request,
                        response=response,
                    )
                if response.status_code >= 400:
                    logger.warning(
                        "Gemini returned non-retryable error",
                        extra={"extra_fields": {"status_code": response.status_code}},
                    )
                    raise AIServiceUnavailableError(
                        code="AI_UPSTREAM_REJECTED",
                        user_message="Could not process this document automatically. Please try again or enter details manually.",
                    )
                data = response.json()
                return self._parse_candidate_json(data)
            except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError) as exc:
                last_exc = exc
                if attempt < attempts - 1:
                    await asyncio.sleep(0.5 * (2**attempt))
                    continue
                logger.warning(
                    "Gemini extraction failed after retries",
                    extra={"extra_fields": {"attempts": attempts, "error_class": type(exc).__name__}},
                )
                raise AIServiceUnavailableError(
                    code="AI_TIMEOUT_OR_UNAVAILABLE",
                    user_message="AI extraction timed out or is temporarily unavailable. Your file was not corrupted; please retry shortly.",
                ) from last_exc

        raise AIServiceUnavailableError(
            code="AI_UNKNOWN",
            user_message="Document extraction could not be completed.",
        )

    @staticmethod
    def _parse_candidate_json(api_payload: dict[str, Any]) -> dict[str, Any]:
        candidates = api_payload.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            raise AIServiceUnavailableError(
                code="AI_EMPTY_RESPONSE",
                user_message="No structured fields could be extracted from the document.",
            )
        parts = candidates[0].get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
        if not text:
            raise AIServiceUnavailableError(
                code="AI_EMPTY_TEXT",
                user_message="No structured fields could be extracted from the document.",
            )
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            raise AIServiceUnavailableError(
                code="AI_INVALID_JSON",
                user_message="Extracted output could not be parsed safely.",
            ) from exc
        if not isinstance(parsed, dict):
            raise AIServiceUnavailableError(
                code="AI_INVALID_SHAPE",
                user_message="Extracted output format was invalid.",
            )
        return parsed
