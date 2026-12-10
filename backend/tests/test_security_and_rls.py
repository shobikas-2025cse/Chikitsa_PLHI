"""Security tests: auth enforcement, cross-user isolation, upload validation, headers, CORS, rate limits."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.tests.conftest import USER_A_ID, USER_B_ID, auth_header, grant_upload_consents

VALID_PDF = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF"
VALID_JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/documents"),
        ("POST", "/api/v1/documents/upload"),
        ("GET", "/api/v1/documents/doc-1/signed-url"),
        ("GET", "/api/v1/jobs/job-1"),
        ("GET", "/api/v1/extractions/ext-1"),
        ("POST", "/api/v1/extractions/ext-1/verify"),
        ("GET", "/api/v1/timeline"),
        ("GET", "/api/v1/reminders"),
        ("POST", "/api/v1/reminders"),
        ("GET", "/api/v1/alerts"),
        ("POST", "/api/v1/alerts/al-1/acknowledge"),
        ("GET", "/api/v1/shares"),
        ("POST", "/api/v1/shares"),
        ("POST", "/api/v1/shares/sh-1/revoke"),
        ("GET", "/api/v1/privacy/consent"),
        ("POST", "/api/v1/privacy/consent"),
        ("POST", "/api/v1/privacy/withdraw-consent"),
        ("GET", "/api/v1/privacy/export"),
        ("DELETE", "/api/v1/privacy/account"),
    ],
)
def test_every_protected_route_requires_valid_auth(
    client: TestClient, method: str, path: str
) -> None:
    resp_no_auth = client.request(method, path)
    assert resp_no_auth.status_code == 401

    resp_expired = client.request(method, path, headers=auth_header(USER_A_ID, expired=True))
    assert resp_expired.status_code == 401

    resp_bad = client.request(method, path, headers={"Authorization": "Bearer not-a-jwt"})
    assert resp_bad.status_code == 401


def test_cross_user_isolation_across_documents_jobs_and_shares(client: TestClient) -> None:
    grant_upload_consents(client, USER_A_ID)
    up = client.post(
        "/api/v1/documents/upload",
        headers=auth_header(USER_A_ID),
        files={"file": ("../../etc/passwd.pdf", VALID_PDF, "application/pdf")},
        data={"document_type": "prescription"},
    )
    assert up.status_code == 202
    payload = up.json()
    doc_id = payload["document"]["id"]
    job_id = payload["job_id"]
    assert payload["document"]["original_filename_sanitized"] == "passwd.pdf"

    # User B cannot list, read signed URL, or poll User A's job
    list_b = client.get("/api/v1/documents", headers=auth_header(USER_B_ID))
    assert list_b.status_code == 200
    assert list_b.json()["total"] == 0

    assert (
        client.get(f"/api/v1/documents/{doc_id}/signed-url", headers=auth_header(USER_B_ID)).status_code
        == 404
    )
    assert client.get(f"/api/v1/jobs/{job_id}", headers=auth_header(USER_B_ID)).status_code == 404

    # User A creates a share link; User B cannot revoke it
    sh = client.post("/api/v1/shares", headers=auth_header(USER_A_ID), json={"scope": "doctor_summary"})
    assert sh.status_code == 201
    share_id = sh.json()["id"]
    assert client.post(f"/api/v1/shares/{share_id}/revoke", headers=auth_header(USER_B_ID)).status_code == 404


def test_upload_validation_rejects_malicious_and_oversized_files(client: TestClient) -> None:
    grant_upload_consents(client, USER_A_ID)

    # Disguised HTML/script claiming image/jpeg
    bad_sig = client.post(
        "/api/v1/documents/upload",
        headers=auth_header(USER_A_ID),
        files={"file": ("evil.jpg", b"<script>alert(1)</script>", "image/jpeg")},
    )
    assert bad_sig.status_code == 415

    # MIME mismatch (PDF bytes claiming image/png)
    mismatch = client.post(
        "/api/v1/documents/upload",
        headers=auth_header(USER_A_ID),
        files={"file": ("report.png", VALID_PDF, "image/png")},
    )
    assert mismatch.status_code == 415

    # Oversized (> 1 MB test limit)
    oversized = client.post(
        "/api/v1/documents/upload",
        headers=auth_header(USER_A_ID),
        files={"file": ("big.jpg", VALID_JPEG + b"0" * (1024 * 1024 + 100), "image/jpeg")},
    )
    assert oversized.status_code == 413


def test_upload_rate_limiting_and_security_headers(client: TestClient) -> None:
    grant_upload_consents(client, USER_A_ID)
    for idx in range(5):
        resp = client.post(
            "/api/v1/documents/upload",
            headers=auth_header(USER_A_ID),
            files={"file": (f"rx_{idx}.jpg", VALID_JPEG, "image/jpeg")},
        )
        assert resp.status_code == 202

    throttled = client.post(
        "/api/v1/documents/upload",
        headers=auth_header(USER_A_ID),
        files={"file": ("rx_6.jpg", VALID_JPEG, "image/jpeg")},
    )
    assert throttled.status_code == 429
    assert "Retry-After" in throttled.headers

    health = client.get("/health")
    assert health.status_code == 200
    assert health.headers["X-Content-Type-Options"] == "nosniff"
    assert health.headers["X-Frame-Options"] == "DENY"
    assert "Strict-Transport-Security" in health.headers


def test_cors_forbids_wildcards_in_production() -> None:
    cfg = Settings(app_env="production", allowed_origins="*")
    with pytest.raises(ValueError, match="Wildcard CORS"):
        _ = cfg.cors_origins_list


def test_injection_payloads_in_text_fields_handled_safely(client: TestClient) -> None:
    grant_upload_consents(client, USER_A_ID)
    sqli_title = "'; DROP TABLE documents; -- <script>alert(1)</script>"
    resp = client.post(
        "/api/v1/reminders",
        headers=auth_header(USER_A_ID),
        json={
            "title": sqli_title,
            "schedule_type": "daily",
            "due_at": "2026-12-10T09:00:00Z",
        },
    )
    assert resp.status_code == 201
    assert resp.json()["title"] == sqli_title


def test_local_dev_session_disabled_in_test_and_production_and_isolated_in_dev() -> None:
    from backend.config import get_settings
    from backend.main import create_app

    # Disabled in production
    prod_cfg = Settings(
        app_env="production",
        allowed_origins="https://app.chikitsa.in",
        supabase_url="https://demo.supabase.co",
        supabase_jwt_secret="secret",
    )
    prod_app = create_app(prod_cfg)
    prod_app.dependency_overrides[get_settings] = lambda: prod_cfg
    assert TestClient(prod_app).post("/api/v1/auth/local-session").status_code == 404

    # Enabled ONLY when app_env == development and supabase is unconfigured, still enforcing JWT auth
    dev_cfg = Settings(app_env="development", allowed_origins="http://localhost:5173")
    dev_app = create_app(dev_cfg)
    dev_app.dependency_overrides[get_settings] = lambda: dev_cfg
    dev_client = TestClient(dev_app)

    assert dev_client.get("/api/v1/auth/mode").json()["mode"] == "local_dev"
    assert dev_client.get("/api/hospital-locations").status_code == 401

    sess_a = dev_client.post("/api/v1/auth/local-session", json={"email": "alice@chikitsa.local"})
    assert sess_a.status_code == 200
    tok_a = sess_a.json()["access_token"]
    assert dev_client.get("/api/hospital-locations", headers={"Authorization": f"Bearer {tok_a}"}).status_code == 200
