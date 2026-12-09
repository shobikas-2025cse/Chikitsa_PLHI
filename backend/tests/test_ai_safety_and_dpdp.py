"""AI safety, deterministic alerts, DPDP rights, log scrubbing, and failure tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.logging_config import scrub_value
from backend.services.store import InMemoryStore, StoreUnavailableError
from backend.tests.conftest import (
    USER_A_ID,
    FakeGeminiExtractor,
    auth_header,
    grant_upload_consents,
)

VALID_PDF = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF"


def test_consent_required_before_upload(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/documents/upload",
        headers=auth_header(USER_A_ID),
        files={"file": ("rx.pdf", VALID_PDF, "application/pdf")},
    )
    assert resp.status_code == 403


def test_unverified_extraction_cannot_trigger_alerts_reminders_or_shares(
    client: TestClient, memory_store: InMemoryStore
) -> None:
    grant_upload_consents(client, USER_A_ID)
    up = client.post(
        "/api/v1/documents/upload",
        headers=auth_header(USER_A_ID),
        files={"file": ("lab.pdf", VALID_PDF, "application/pdf")},
    )
    assert up.status_code == 202
    job_id = up.json()["job_id"]
    assert client.get(f"/api/v1/jobs/{job_id}", headers=auth_header(USER_A_ID)).json()["status"] == "succeeded"

    # Extraction exists and is unverified; timeline and alerts must remain empty
    ext_id = next(iter(memory_store.extractions.keys()))
    assert memory_store.extractions[ext_id]["verification_status"] == "unverified"
    assert client.get("/api/v1/timeline", headers=auth_header(USER_A_ID)).json()["total"] == 0
    assert client.get("/api/v1/alerts", headers=auth_header(USER_A_ID)).json()["total"] == 0

    # Linking a reminder to unverified extraction must fail with 400
    rem = client.post(
        "/api/v1/reminders",
        headers=auth_header(USER_A_ID),
        json={
            "source_extraction_id": ext_id,
            "title": "Follow-up blood sugar",
            "schedule_type": "once",
            "due_at": "2026-12-15T08:00:00Z",
        },
    )
    assert rem.status_code == 400

    # Verify extraction -> deterministic alert created & timeline populated
    verify = client.post(
        f"/api/v1/extractions/{ext_id}/verify",
        headers=auth_header(USER_A_ID),
        json={
            "action": "verify",
            "event_type": "lab",
            "title": "HbA1c & Fasting Glucose",
            "event_date": "2026-12-01",
            "verified_json": {"metrics": {"hba1c_percent": 7.8, "fasting_glucose_mg_dl": 142}},
        },
    )
    assert verify.status_code == 200
    assert len(verify.json()["alerts_created"]) == 2
    assert client.get("/api/v1/timeline", headers=auth_header(USER_A_ID)).json()["total"] == 1


def test_share_link_lifecycle_and_revocation(client: TestClient, memory_store: InMemoryStore) -> None:
    grant_upload_consents(client, USER_A_ID)
    up = client.post(
        "/api/v1/documents/upload",
        headers=auth_header(USER_A_ID),
        files={"file": ("lab.pdf", VALID_PDF, "application/pdf")},
    )
    assert up.status_code == 202
    ext_id = next(iter(memory_store.extractions.keys()))
    client.post(
        f"/api/v1/extractions/{ext_id}/verify",
        headers=auth_header(USER_A_ID),
        json={
            "action": "verify",
            "event_type": "lab",
            "title": "Verified Lab",
            "event_date": "2026-12-01",
            "verified_json": {},
        },
    )

    sh = client.post("/api/v1/shares", headers=auth_header(USER_A_ID), json={"scope": "doctor_summary"})
    assert sh.status_code == 201
    share_id = sh.json()["id"]
    token = sh.json()["share_token"]

    pub = client.get(f"/api/v1/shares/public/{token}")
    assert pub.status_code == 200
    assert "does not diagnose" in pub.json()["medical_disclaimer"]
    assert len(pub.json()["events"]) == 1

    rev = client.post(f"/api/v1/shares/{share_id}/revoke", headers=auth_header(USER_A_ID))
    assert rev.status_code == 200
    assert client.get(f"/api/v1/shares/public/{token}").status_code == 404


def test_dpdp_export_withdraw_and_full_account_deletion(
    client: TestClient, memory_store: InMemoryStore
) -> None:
    grant_upload_consents(client, USER_A_ID)
    up = client.post(
        "/api/v1/documents/upload",
        headers=auth_header(USER_A_ID),
        files={"file": ("rx.pdf", VALID_PDF, "application/pdf")},
    )
    assert up.status_code == 202

    exported = client.get("/api/v1/privacy/export", headers=auth_header(USER_A_ID))
    assert exported.status_code == 200
    assert len(exported.json()["documents"]) == 1
    assert len(exported.json()["consent_records"]) == 2

    withdraw = client.post(
        "/api/v1/privacy/withdraw-consent",
        headers=auth_header(USER_A_ID),
        json={"consent_type": "ai_processing"},
    )
    assert withdraw.status_code == 200
    assert withdraw.json()["withdrawn_count"] == 1

    # New upload blocked after withdrawing AI consent
    blocked = client.post(
        "/api/v1/documents/upload",
        headers=auth_header(USER_A_ID),
        files={"file": ("rx2.pdf", VALID_PDF, "application/pdf")},
    )
    assert blocked.status_code == 403

    deleted = client.request(
        "DELETE",
        "/api/v1/privacy/account",
        headers=auth_header(USER_A_ID),
        json={"confirm_phrase": "DELETE MY ACCOUNT"},
    )
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    assert deleted.json()["storage_objects_removed"] == 1
    assert len(memory_store.documents) == 0
    assert len(memory_store.storage_objects) == 0


def test_gemini_failure_saves_no_partial_timeline_and_db_outage_returns_503(
    client: TestClient,
    memory_store: InMemoryStore,
    fake_extractor: FakeGeminiExtractor,
) -> None:
    grant_upload_consents(client, USER_A_ID)
    fake_extractor.should_fail = True

    up = client.post(
        "/api/v1/documents/upload",
        headers=auth_header(USER_A_ID),
        files={"file": ("rx.pdf", VALID_PDF, "application/pdf")},
    )
    assert up.status_code == 202
    job_id = up.json()["job_id"]
    job = client.get(f"/api/v1/jobs/{job_id}", headers=auth_header(USER_A_ID)).json()
    assert job["status"] == "failed"
    assert "temporarily unavailable" in job["error_message"]
    assert len(memory_store.timeline_events) == 0

    # Simulate DB outage -> clean 503 with zero stack trace
    async def broken_list(*_args, **_kwargs):
        raise StoreUnavailableError("db unreachable")

    memory_store.list_documents = broken_list  # type: ignore[method-assign]
    outage = client.get("/api/v1/documents", headers=auth_header(USER_A_ID))
    assert outage.status_code == 503
    assert outage.json()["error"] == "service_unavailable"
    assert "Traceback" not in outage.text


def test_log_scrubber_redacts_phi_and_tokens() -> None:
    scrubbed = scrub_value(
        "payload",
        {
            "authorization": "Bearer secret.jwt.token",
            "diagnosis": "Type 2 Diabetes",
            "notes": "Sensitive patient notes",
            "message_note": "Contact user@example.com with Bearer abc.def",
        },
    )
    assert scrubbed["authorization"] == "[REDACTED]"
    assert scrubbed["diagnosis"] == "[REDACTED]"
    assert scrubbed["notes"] == "[REDACTED]"
    assert "[REDACTED_EMAIL]" in scrubbed["message_note"]
    assert "abc.def" not in scrubbed["message_note"]
