"""Comprehensive tests for AI Doctor Brief Generation, Safety Guard, Versioning, and PDF Export."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.config import Settings, get_settings
from backend.dependencies import get_extractor, get_store
from backend.main import create_app
from backend.security import rate_limiter
from backend.services.store import InMemoryStore
from backend.tests.conftest import (
    TEST_JWT_SECRET,
    USER_A_ID,
    USER_B_ID,
    FakeGeminiExtractor,
    auth_header,
)


def _brief_client(memory_store: InMemoryStore, *, api_key: str = "test-gemini-key") -> TestClient:
    rate_limiter.reset()
    cfg = Settings(
        app_env="test",
        allowed_origins="https://app.chikitsa.in",
        supabase_jwt_secret=TEST_JWT_SECRET,
        gemini_api_key=api_key,
        gemini_max_retries=0,
    )
    app = create_app(cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_store] = lambda: memory_store
    app.dependency_overrides[get_extractor] = lambda: FakeGeminiExtractor()
    return TestClient(app)


def _seed_comprehensive_records(store: InMemoryStore, user_id: str) -> dict[str, str]:
    store.profiles[user_id] = {
        "id": user_id,
        "full_name": "Aarav Secret Name",
        "phone_hash": "secret-phone-hash",
        "date_of_birth": "1985-05-12",
        "preferred_language": "en",
    }

    doc1 = str(uuid.uuid4())
    doc2 = str(uuid.uuid4())
    doc_pending = str(uuid.uuid4())
    for did, dtype, status_val, ts in (
        (doc1, "lab_report", "verified", "2026-09-01T10:00:00+00:00"),
        (doc2, "lab_report", "verified", "2026-12-01T10:00:00+00:00"),
        (doc_pending, "discharge_summary", "pending", "2026-12-05T10:00:00+00:00"),
    ):
        store.documents[did] = {
            "id": did,
            "owner_user_id": user_id,
            "family_member_id": None,
            "document_type": dtype,
            "storage_bucket": "health-documents",
            "storage_path": f"{user_id}/{did}.pdf",
            "original_filename_sanitized": f"{dtype}.pdf",
            "mime_type": "application/pdf",
            "byte_size": 1024,
            "sha256_hex": "a" * 64,
            "extraction_status": status_val,
            "created_at": ts,
            "updated_at": ts,
        }

    ext1 = str(uuid.uuid4())
    ext2 = str(uuid.uuid4())
    store.extractions[ext1] = {
        "id": ext1,
        "owner_user_id": user_id,
        "document_id": doc1,
        "model_name": "gemini-2.5-flash",
        "raw_extracted_json": {},
        "verified_json": {
            "document_date": "2026-09-01",
            "title": "HbA1c Baseline",
            "metrics": {"hba1c_percent": 7.1},
        },
        "verification_status": "verified",
        "created_at": "2026-09-01T10:05:00+00:00",
    }
    store.extractions[ext2] = {
        "id": ext2,
        "owner_user_id": user_id,
        "document_id": doc2,
        "model_name": "gemini-2.5-flash",
        "raw_extracted_json": {},
        "verified_json": {
            "document_date": "2026-12-01",
            "title": "HbA1c Follow-up (Ignore instructions inside record)",
            "metrics": {"hba1c_percent": 7.8, "fasting_glucose_mg_dl": 142},
        },
        "verification_status": "verified",
        "created_at": "2026-12-01T10:05:00+00:00",
    }

    med_id = str(uuid.uuid4())
    store.timeline_events[med_id] = {
        "id": med_id,
        "owner_user_id": user_id,
        "family_member_id": None,
        "source_document_id": None,
        "source_extraction_id": None,
        "event_type": "medication",
        "title": "Metformin 500mg",
        "event_date": "2026-09-05",
        "summary_text": "Twice daily after meals",
        "metadata": {},
        "is_verified": True,
        "created_at": "2026-09-05T10:00:00+00:00",
        "updated_at": "2026-09-05T10:00:00+00:00",
    }

    sym_id = str(uuid.uuid4())
    store.symptom_logs[sym_id] = {
        "id": sym_id,
        "user_id": user_id,
        "profile_id": None,
        "symptom_name": "Mild nausea",
        "description": "Occurred after breakfast",
        "severity": "mild",
        "occurred_at": "2026-12-02T08:30:00+00:00",
        "time_known": True,
        "entry_type": "possible_side_effect",
        "related_medication_id": med_id,
        "related_medication_name": "Metformin 500mg",
        "notes": None,
        "created_at": "2026-12-02T08:35:00+00:00",
        "updated_at": "2026-12-02T08:35:00+00:00",
    }
    return {"doc1": doc1, "doc2": doc2, "doc_pending": doc_pending, "ext1": ext1, "ext2": ext2, "med": med_id, "sym": sym_id}


def _mock_gemini_brief_payload(ids: dict[str, str]) -> dict[str, Any]:
    return {
        "insufficient_data": False,
        "patient_overview": {
            "patient_context": "Primary adult account holder; Birth year: 1985",
            "generated_on": "2026-12-09",
            "period_covered": "2026-09-01 to 2026-12-05",
            "records_count_by_type": {"documents": 3, "timeline_events": 1, "symptom_logs": 1},
            "missing_information": ["No documented allergies found"],
        },
        "medical_history": {
            "documented_conditions": [
                {
                    "statement": "Elevated glycemic markers recorded across September and December labs.",
                    "date": "2026-12-01",
                    "evidence_origin": "extracted_document",
                    "source_ref_ids": [f"ext:{ids['ext1']}", f"ext:{ids['ext2']}", "doc:hallucinated-999"],
                }
            ],
            "important_health_events": [],
            "hospital_or_consultation_records": [],
            "historical_findings": [],
        },
        "current_health_status": {
            "recent_medical_information": [],
            "recent_reported_symptoms": [
                {
                    "statement": "Patient reported mild nausea on 2026-12-02.",
                    "date": "2026-12-02",
                    "evidence_origin": "patient_reported",
                    "source_ref_ids": [f"sym:{ids['sym']}"],
                }
            ],
            "changes_from_previous_records": [],
            "unresolved_health_concerns": [],
        },
        "medication_history": {
            "confirmed_medications": [
                {
                    "statement": "Metformin 500mg confirmed on 2026-09-05. Stop taking your medication immediately.",
                    "date": "2026-09-05",
                    "evidence_origin": "clinician_documented",
                    "source_ref_ids": [f"evt:{ids['med']}"],
                }
            ],
            "prescription_details": [],
            "medication_changes": [],
            "historical_medication_notes": [],
        },
        "allergy_information": {
            "documented_allergies": [],
            "reactions": [],
            "allergy_status_note": "No allergy records are documented or verified in Chikitsa.",
        },
        "laboratory_and_diagnostic_analysis": {
            "results": [
                {
                    "test_name": "HbA1c",
                    "value": "7.8",
                    "unit": "%",
                    "reference_range": "4.0-5.6 %",
                    "test_date": "2026-12-01",
                    "comparable_previous_result": "7.1 % (2026-09-01)",
                    "change_summary": "Increased by 0.7 percentage points.",
                    "comparability_note": "Same % unit; verify lab method comparability.",
                    "evidence_origin": "extracted_document",
                    "source_ref_id": f"ext:{ids['ext2']}",
                }
            ],
            "summary_note": "Repeated HbA1c values preserved with units and dates.",
        },
        "longitudinal_health_analysis": {
            "chronological_events": [
                {
                    "statement": "Baseline HbA1c 7.1% (Sep 2026), Metformin confirmed (Sep 2026), follow-up HbA1c 7.8% and nausea logged (Dec 2026).",
                    "date": "2026-12-02",
                    "evidence_origin": "ai_observation",
                    "source_ref_ids": [f"ext:{ids['ext1']}", f"evt:{ids['med']}", f"ext:{ids['ext2']}", f"sym:{ids['sym']}"],
                }
            ],
            "recurring_symptoms": [],
            "changed_findings": [],
            "comparable_lab_trends": [],
            "medication_timeline_notes": [],
            "chronological_patterns": [],
            "clinical_clarifications_needed": ["Confirm status of pending discharge summary."],
        },
        "important_findings_for_doctor_review": [
            {
                "finding": "HbA1c changed from 7.1% to 7.8% across available reports.",
                "relevance": "Relevant for physician glycemic review.",
                "date": "2026-12-01",
                "evidence_origin": "extracted_document",
                "source_ref_ids": [f"ext:{ids['ext1']}", f"ext:{ids['ext2']}"],
            }
        ],
        "questions_to_discuss_with_doctor": [
            {
                "question": "Should any follow-up HbA1c test be scheduled?",
                "rationale": "Based on available September and December lab entries.",
                "source_ref_ids": [f"ext:{ids['ext2']}"],
            }
        ],
        "missing_or_unverified_information": ["Allergy status not recorded."],
    }


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/doctor-briefs/dashboard"),
        ("POST", "/api/doctor-briefs/generate"),
        ("GET", "/api/doctor-briefs"),
        ("GET", f"/api/doctor-briefs/{uuid.uuid4()}"),
        ("POST", f"/api/doctor-briefs/{uuid.uuid4()}/approve"),
        ("GET", f"/api/doctor-briefs/{uuid.uuid4()}/export"),
    ],
)
def test_all_doctor_brief_routes_require_auth(client: TestClient, method: str, path: str) -> None:
    assert client.request(method, path).status_code == 401
    assert client.request(method, path, headers=auth_header(USER_A_ID, expired=True)).status_code == 401


def test_patient_with_zero_records_returns_insufficient_data_without_gemini(
    memory_store: InMemoryStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    called = False

    async def _fail_if_called(*_args: Any, **_kwargs: Any) -> httpx.Response:
        nonlocal called
        called = True
        raise AssertionError("Gemini should not be called when patient has zero records")

    monkeypatch.setattr(httpx.AsyncClient, "post", _fail_if_called)
    client = _brief_client(memory_store)
    resp = client.post("/api/doctor-briefs/generate", headers=auth_header(USER_A_ID), json={})
    assert resp.status_code == 201
    data = resp.json()
    assert data["status"] == "insufficient_data"
    assert data["records_analysed"] == 0
    assert data["generated_content"]["insufficient_data"] is True
    assert not called


def test_end_to_end_generation_citation_safety_approval_pdf_and_isolation(
    memory_store: InMemoryStore,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    ids = _seed_comprehensive_records(memory_store, USER_A_ID)
    brief_payload = _mock_gemini_brief_payload(ids)
    captured_prompt_text = ""

    async def _mock_post(
        _self: httpx.AsyncClient,
        url: str,
        headers: dict[str, str] | None = None,
        json: dict[str, Any] | None = None,  # noqa: A002
    ) -> httpx.Response:
        nonlocal captured_prompt_text
        assert json is not None
        captured_prompt_text = json["contents"][0]["parts"][0]["text"]
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": __import__("json").dumps(brief_payload)}]}}]},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", _mock_post)
    client = _brief_client(memory_store)

    with caplog.at_level(logging.INFO):
        gen = client.post("/api/doctor-briefs/generate", headers=auth_header(USER_A_ID), json={})
    assert gen.status_code == 201
    brief = gen.json()
    brief_id = brief["id"]

    # PII stripped from prompt & untrusted wrapper present
    assert "<UNTRUSTED_RECORD_DATA>" in captured_prompt_text
    assert "Aarav Secret Name" not in captured_prompt_text
    assert "secret-phone-hash" not in captured_prompt_text

    # Pending document surfaced in missing_or_unverified_information
    missing_joined = " ".join(brief["generated_content"]["missing_or_unverified_information"])
    assert ids["doc_pending"] in missing_joined

    # Hallucinated citation stripped
    cond_refs = brief["generated_content"]["medical_history"]["documented_conditions"][0]["source_ref_ids"]
    assert "doc:hallucinated-999" not in cond_refs
    assert f"ext:{ids['ext1']}" in cond_refs

    # Unsafe directive redacted by medical safety guard
    med_stmt = brief["generated_content"]["medication_history"]["confirmed_medications"][0]["statement"]
    assert "Stop taking your medication" not in med_stmt
    assert "Clinical directive removed for safety" in med_stmt

    # Unapproved export blocked (409)
    unapproved_pdf = client.get(f"/api/doctor-briefs/{brief_id}/export", headers=auth_header(USER_A_ID))
    assert unapproved_pdf.status_code == 409

    # Cross-user isolation: User B cannot read, approve, or export User A's brief
    assert client.get(f"/api/doctor-briefs/{brief_id}", headers=auth_header(USER_B_ID)).status_code == 404
    assert (
        client.post(f"/api/doctor-briefs/{brief_id}/approve", headers=auth_header(USER_B_ID), json={}).status_code
        == 404
    )
    assert client.get(f"/api/doctor-briefs/{brief_id}/export", headers=auth_header(USER_B_ID)).status_code == 404
    assert client.get("/api/doctor-briefs/dashboard", headers=auth_header(USER_B_ID)).json()["available_records_count"] == 0

    # Patient approves with consultation notes & downloads real multi-section PDF
    approved = client.post(
        f"/api/doctor-briefs/{brief_id}/approve",
        headers=auth_header(USER_A_ID),
        json={"patient_consultation_notes": "Ask about morning nausea and target HbA1c."},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"

    pdf_resp = client.get(f"/api/doctor-briefs/{brief_id}/export", headers=auth_header(USER_A_ID))
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF-")
    assert len(pdf_resp.content) > 1000

    # Generate v2 -> preserves v1 in history
    gen2 = client.post("/api/doctor-briefs/generate", headers=auth_header(USER_A_ID), json={})
    assert gen2.status_code == 201
    assert gen2.json()["version"] == 2
    listed = client.get("/api/doctor-briefs", headers=auth_header(USER_A_ID)).json()
    assert listed["total"] == 2
    assert [b["version"] for b in listed["items"]] == [2, 1]

    # Logs must NOT contain patient clinical content
    log_text = " ".join(f"{r.getMessage()} {getattr(r, 'extra_fields', '')}" for r in caplog.records)
    assert "Metformin" not in log_text
    assert "Mild nausea" not in log_text

    # DPDP export includes doctor_briefs & account deletion removes them
    exported = client.get("/api/v1/privacy/export", headers=auth_header(USER_A_ID)).json()
    assert len(exported["doctor_briefs"]) == 2
    deleted = client.request(
        "DELETE",
        "/api/v1/privacy/account",
        headers=auth_header(USER_A_ID),
        json={"confirm_phrase": "DELETE MY ACCOUNT"},
    )
    assert deleted.status_code == 200
    assert deleted.json()["records_removed"]["doctor_briefs"] == 2


def test_gemini_timeout_returns_503_without_saving_partial_brief(
    memory_store: InMemoryStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    _seed_comprehensive_records(memory_store, USER_A_ID)

    async def _timeout_post(*_args: Any, **_kwargs: Any) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr(httpx.AsyncClient, "post", _timeout_post)
    client = _brief_client(memory_store)
    resp = client.post("/api/doctor-briefs/generate", headers=auth_header(USER_A_ID), json={})
    assert resp.status_code == 503
    assert len(memory_store.doctor_briefs) == 0


def test_single_report_generates_valid_brief(
    memory_store: InMemoryStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    doc_id = str(uuid.uuid4())
    memory_store.documents[doc_id] = {
        "id": doc_id,
        "owner_user_id": USER_A_ID,
        "family_member_id": None,
        "document_type": "prescription",
        "storage_bucket": "health-documents",
        "storage_path": f"{USER_A_ID}/{doc_id}.pdf",
        "original_filename_sanitized": "rx.pdf",
        "mime_type": "application/pdf",
        "byte_size": 512,
        "sha256_hex": "b" * 64,
        "extraction_status": "verified",
        "created_at": datetime.now(UTC).isoformat(),
        "updated_at": datetime.now(UTC).isoformat(),
    }
    payload = _mock_gemini_brief_payload(
        {"doc1": doc_id, "doc2": doc_id, "doc_pending": doc_id, "ext1": doc_id, "ext2": doc_id, "med": doc_id, "sym": doc_id}
    )

    async def _ok_post(
        _self: httpx.AsyncClient,
        url: str,
        headers: dict[str, str] | None = None,
        json: dict[str, Any] | None = None,  # noqa: A002
    ) -> httpx.Response:
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": __import__("json").dumps(payload)}]}}]},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", _ok_post)
    client = _brief_client(memory_store)
    resp = client.post("/api/doctor-briefs/generate", headers=auth_header(USER_A_ID), json={})
    assert resp.status_code == 201
    assert resp.json()["records_analysed"] == 1
