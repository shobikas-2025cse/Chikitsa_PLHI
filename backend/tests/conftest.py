import os

import pytest
from fastapi.testclient import TestClient

# Provide safe test defaults before importing backend.main / backend.config.
os.environ.setdefault("SUPABASE_URL", "https://test-project.supabase.co")
os.environ.setdefault("SUPABASE_ANON_KEY", "test-anon-key")
os.environ.setdefault("APP_ENVIRONMENT", "development")
os.environ.setdefault("CORS_ALLOWED_ORIGINS", "http://localhost:5173")

from backend.dependencies.auth import get_authenticated_user  # noqa: E402
from backend.main import app  # noqa: E402


@pytest.fixture
def client() -> TestClient:
    """FastAPI TestClient without auth override (tests real auth rejection)."""
    app.dependency_overrides.clear()
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def authenticated_client() -> TestClient:
    """FastAPI TestClient with get_authenticated_user mocked."""
    app.dependency_overrides[get_authenticated_user] = lambda: {
        "id": "test-user-123",
        "email": "test@example.com",
    }
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
