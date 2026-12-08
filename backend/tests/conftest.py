"""Shared fixtures for security, AI-safety, DPDP, and failure tests."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.dependencies import get_extractor, get_store
from backend.main import create_app
from backend.security import rate_limiter
from backend.services.gemini_service import AIServiceUnavailableError
from backend.services.store import InMemoryStore

TEST_JWT_SECRET = "test-only-hs256-secret-key-minimum-32-bytes"
USER_A_ID = "11111111-1111-4111-8111-111111111111"
USER_B_ID = "22222222-2222-4222-8222-222222222222"


class FakeGeminiExtractor:
    """Deterministic fake Gemini extractor for integration and failure testing."""

    def __init__(self) -> None:
        self.should_fail = False

    async def extract_document(self, *, file_bytes: bytes, mime_type: str) -> dict[str, Any]:
        if self.should_fail:
            raise AIServiceUnavailableError(
                code="AI_TIMEOUT_OR_UNAVAILABLE",
                user_message="AI extraction timed out or is temporarily unavailable.",
            )
        return {
            "document_category": "lab_report",
            "document_date": "2026-12-01",
            "title": "Fasting Lab Panel",
            "medications": [],
            "metrics": {"hba1c_percent": 7.8, "fasting_glucose_mg_dl": 142},
            "notes": f"Processed {len(file_bytes)} bytes ({mime_type})",
        }


def make_jwt(user_id: str, expired: bool = False) -> str:
    now = datetime.now(UTC)
    exp = now - timedelta(minutes=5) if expired else now + timedelta(minutes=30)
    payload = {
        "sub": user_id,
        "aud": "authenticated",
        "role": "authenticated",
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    return jwt.encode(payload, TEST_JWT_SECRET, algorithm="HS256")


@pytest.fixture()
def test_settings() -> Settings:
    return Settings(
        app_env="test",
        allowed_origins="https://app.chikitsa.in",
        supabase_jwt_secret=TEST_JWT_SECRET,
        max_upload_bytes=1024 * 1024,
        rate_limit_upload_per_minute=5,
        rate_limit_auth_per_minute=10,
        rate_limit_api_per_minute=60,
        daily_ai_quota_per_user=20,
    )


@pytest.fixture()
def memory_store() -> InMemoryStore:
    return InMemoryStore()


@pytest.fixture()
def fake_extractor() -> FakeGeminiExtractor:
    return FakeGeminiExtractor()


@pytest.fixture()
def client(
    test_settings: Settings,
    memory_store: InMemoryStore,
    fake_extractor: FakeGeminiExtractor,
) -> TestClient:
    rate_limiter.reset()
    app = create_app(test_settings)
    from backend.config import get_settings

    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_store] = lambda: memory_store
    app.dependency_overrides[get_extractor] = lambda: fake_extractor
    return TestClient(app)


def auth_header(user_id: str, expired: bool = False) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_jwt(user_id, expired=expired)}"}


def grant_upload_consents(client: TestClient, user_id: str) -> None:
    for consent_type in ("document_upload", "ai_processing"):
        resp = client.post(
            "/api/v1/privacy/consent",
            headers=auth_header(user_id),
            json={
                "consent_type": consent_type,
                "consent_version": "2026-12-01-v1",
                "privacy_policy_version": "2026-12-01-v1",
                "terms_version": "2026-12-01-v1",
                "granted": True,
                "purpose": "Synthetic test consent for health document storage and extraction.",
                "ai_provider_disclosed": True,
            },
        )
        assert resp.status_code == 201
