from __future__ import annotations

import io
import json
from types import SimpleNamespace
from uuid import uuid4

from PIL import Image
import pymupdf
import pytest

from backend.config import Settings
from backend.dependencies.auth import get_current_user_supabase_client
from backend.main import app
from backend.routes import documents as documents_route
from backend.services.ai_extraction_service import extract_structured_medical_data
from backend.services.document_naming import (
    generate_display_name,
    resolve_document_display_name,
    sanitize_original_filename,
)
from backend.services.image_extractor import extract_text_from_image
from backend.schemas.documents import ExtractedPage, PdfExtractionData


class _MissingDisplayNameColumnError(Exception):
    code = "42703"

    def __str__(self) -> str:
        return "column medical_documents.display_name does not exist"


class _FakeStorageBucket:
    def __init__(self) -> None:
        self.stored: dict[str, bytes] = {}

    def upload(self, path, data, file_options=None):
        self.stored[path] = data
        return SimpleNamespace(path=path)

    def download(self, path):
        return self.stored[path]

    def list(self, prefix=""):
        clean = prefix.rstrip("/") + "/" if prefix else ""
        return [
            {"name": path[len(clean) :]}
            for path in self.stored
            if not clean or path.startswith(clean)
        ]

    def remove(self, paths):
        for p in paths:
            self.stored.pop(p, None)


class _FakeQuery:
    def __init__(self, rows: list[dict], *, simulate_missing_display_name: bool = False) -> None:
        self.rows = rows
        self.simulate_missing_display_name = simulate_missing_display_name
        self.selected_fields = ""
        self.filters: list[tuple[str, str, object]] = []
        self.insert_payload = None
        self.update_payload = None
        self.exact_count = False

    def select(self, fields="*", count=None):
        self.selected_fields = fields
        self.exact_count = count == "exact"
        return self

    def eq(self, key, value):
        self.filters.append(("eq", key, value))
        return self

    def in_(self, key, values):
        self.filters.append(("in", key, [str(v) for v in values]))
        return self

    def limit(self, _count):
        return self

    def range(self, _start, _end):
        return self

    def insert(self, payload):
        self.insert_payload = payload
        return self

    def update(self, payload):
        self.update_payload = payload
        return self

    def execute(self):
        if self.simulate_missing_display_name:
            if "display_name" in self.selected_fields:
                raise _MissingDisplayNameColumnError()
            if isinstance(self.insert_payload, dict) and "display_name" in self.insert_payload:
                raise _MissingDisplayNameColumnError()
            if isinstance(self.update_payload, dict) and "display_name" in self.update_payload:
                raise _MissingDisplayNameColumnError()

        if self.insert_payload is not None:
            row = dict(self.insert_payload)
            self.rows.append(row)
            return SimpleNamespace(data=[row], count=1)

        matched = list(self.rows)
        for op, key, val in self.filters:
            if op == "eq":
                matched = [r for r in matched if r.get(key) == val or str(r.get(key)) == str(val)]
            elif op == "in":
                matched = [r for r in matched if str(r.get(key)) in val]

        if self.update_payload is not None:
            for row in matched:
                row.update(self.update_payload)
            return SimpleNamespace(data=matched, count=len(matched))

        return SimpleNamespace(data=matched, count=len(matched) if self.exact_count else None)


class _FakeSupabase:
    def __init__(self, user_id: str, *, simulate_missing_display_name: bool = False) -> None:
        self.user_id = user_id
        self.profile_id = str(uuid4())
        self.other_profile_id = str(uuid4())
        self.bucket = _FakeStorageBucket()
        self.storage = SimpleNamespace(from_=lambda _name: self.bucket)
        self.simulate_missing_display_name = simulate_missing_display_name
        self.tables = {
            "health_profiles": [
                {"id": self.profile_id, "user_id": user_id, "full_name": "Test Patient"},
                {"id": self.other_profile_id, "user_id": "other-user", "full_name": "Other Patient"},
            ],
            "medical_documents": [],
            "health_records": [],
            "prescription_items": [],
        }

    def table(self, name):
        return _FakeQuery(
            self.tables[name],
            simulate_missing_display_name=(
                self.simulate_missing_display_name and name == "medical_documents"
            ),
        )

    def rpc(self, name, params):
        assert name == "confirm_medical_document"
        doc_id = params["p_document_id"]
        records = params["p_records"]
        for doc in self.tables["medical_documents"]:
            if doc["id"] == doc_id:
                doc["extraction_status"] = "confirmed"
                if isinstance(doc.get("extracted_data"), dict):
                    doc["extracted_data"]["verification_status"] = "confirmed"
        for idx, rec in enumerate(records):
            self.tables["health_records"].append(
                {"id": f"rec-{idx}", "document_id": doc_id, "verified": True, **rec}
            )
        return SimpleNamespace(
            execute=lambda: SimpleNamespace(
                data={"status": "confirmed", "records_inserted": len(records)}
            )
        )


def _pdf_bytes(text: str = "KR LABORATORY Complete Blood Count Hemoglobin 13.8 g/dL") -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    return doc.tobytes()


def _img_bytes(fmt: str) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (60, 40), (255, 255, 255)).save(buf, format=fmt)
    return buf.getvalue()


def test_generate_display_name_priority_and_no_fake_metadata():
    assert (
        generate_display_name(
            patient_name="Sethukamal",
            provider_name="KONGUNAD HOSPITALS PVT LTD",
            report_category="PRESCRIPTION FORM",
            document_type="prescription",
            fallback_file_name="WhatsApp Image 2026-12-15 at 12.03.16 AM.jpeg",
        )
        == "Sethukamal – KONGUNAD HOSPITALS PVT LTD – Prescription"
    )
    assert (
        generate_display_name(
            patient_name="Sethukamal",
            provider_name="ABC Laboratory",
            report_category="Complete Blood Count",
            document_type="lab_report",
            fallback_file_name="049394.pdf",
        )
        == "Sethukamal – ABC Laboratory – Complete Blood Count"
    )
    assert (
        generate_display_name(
            patient_name="Sethukamal",
            provider_name="XYZ Hospital",
            report_category="Discharge Summary",
            document_type="lab_report",
            fallback_file_name="discharge.pdf",
        )
        == "Sethukamal – XYZ Hospital – Discharge Summary"
    )
    # Missing patient -> provider + category
    assert (
        generate_display_name(
            provider_name="KR LABORATORY",
            report_category="Complete Blood Count",
            fallback_file_name="049394.pdf",
        )
        == "KR LABORATORY – Complete Blood Count"
    )
    # Missing category -> provider only (or patient + provider + document type when known)
    assert (
        generate_display_name(
            provider_name="KR LABORATORY",
            report_category=None,
            fallback_file_name="Blood_Report.pdf",
        )
        == "KR LABORATORY"
    )
    # Missing provider -> patient + category
    assert (
        generate_display_name(
            patient_name="Sethukamal",
            provider_name=None,
            report_category="Lipid Profile",
            document_type="lab_report",
            fallback_file_name="049394.pdf",
        )
        == "Sethukamal – Lipid Profile"
    )
    # Placeholder/missing metadata -> exact original filename fallback
    assert (
        generate_display_name(
            patient_name="Patient",
            provider_name="Unknown",
            report_category="N/A",
            fallback_file_name="WhatsApp_Image_2026.jpeg",
        )
        == "WhatsApp_Image_2026.jpeg"
    )
    assert (
        sanitize_original_filename(r"C:\fakepath\Blood_Report_November.pdf")
        == "Blood_Report_November.pdf"
    )


def test_ai_extraction_populates_patient_provider_category_and_display_name():
    payload = {
        "patient_name": "Mr. SURYA K",
        "provider_name": "KR LABORATORY",
        "report_category": "Complete Blood Count",
        "lab_results": [
            {
                "test_name": "Complete Blood Count",
                "parameter": "Hemoglobin",
                "result_value": "13.4",
                "unit": "g/dL",
                "reference_range": "12-16",
                "report_date": "2026-11-27",
                "evidence_text": "Hemoglobin 13.4 g/dL",
                "needs_review": False,
                "review_reason": None,
            }
        ],
        "warnings": [],
    }
    fake_client = SimpleNamespace(
        models=SimpleNamespace(
            generate_content=lambda **_kwargs: SimpleNamespace(text=json.dumps(payload))
        )
    )
    pdf_data = PdfExtractionData(
        filename="Blood_Report_November.pdf",
        total_pages=1,
        extraction_status="completed",
        ocr_required=False,
        pages=[ExtractedPage(page_number=1, text="Mr. SURYA K KR LABORATORY CBC", ocr_required=False)],
    )
    settings = Settings(
        supabase_url="https://test-project.supabase.co",
        supabase_anon_key="test-anon-key",
        gemini_api_key="real-looking-test-key",
        cors_allowed_origins="http://localhost:5173",
    )
    result = extract_structured_medical_data(
        pdf_data, "lab_report", settings=settings, client=fake_client
    )
    assert result.filename == "Blood_Report_November.pdf"
    assert result.patient_name == "Mr. SURYA K"
    assert result.provider_name == "KR LABORATORY"
    assert result.report_category == "Complete Blood Count"
    assert result.display_name == "Mr. SURYA K – KR LABORATORY – Complete Blood Count"


@pytest.mark.parametrize(
    ("filename", "mime", "content_fn", "patient", "provider", "category", "expected_display"),
    [
        ("Blood_Report_November.pdf", "application/pdf", _pdf_bytes, "Mr. SURYA K", "KR LABORATORY", "Complete Blood Count", "Mr. SURYA K – KR LABORATORY – Complete Blood Count"),
        ("CBC_Report.jpg", "image/jpeg", lambda: _img_bytes("JPEG"), "MRS. KARTHIYAYINI", "SREE SAROPALS LAB & ECG", "COMPLETE BLOOD COUNT WITH ESR", "MRS. KARTHIYAYINI – SREE SAROPALS LAB & ECG – COMPLETE BLOOD COUNT WITH ESR"),
        ("WhatsApp_Image_2026.jpeg", "image/jpeg", lambda: _img_bytes("JPEG"), None, None, "Lipid Profile", "Test Patient – Lipid Profile"),
        ("Scan_Report.png", "image/png", lambda: _img_bytes("PNG"), None, None, None, "Test Patient – Lab Report"),
    ],
)
def test_upload_preserves_original_filename_and_generates_display_name(
    authenticated_client,
    monkeypatch,
    filename,
    mime,
    content_fn,
    patient,
    provider,
    category,
    expected_display,
):
    db = _FakeSupabase("test-user-123")
    app.dependency_overrides[get_current_user_supabase_client] = lambda: db

    monkeypatch.setattr(
        documents_route,
        "extract_text_from_image",
        lambda arr, fname: extract_text_from_image(
            arr,
            fname,
            engine=SimpleNamespace(
                predict=lambda _img: [SimpleNamespace(json={"res": {"rec_texts": ["Hemoglobin 13.4 g/dL"]}})]
            ),
        ),
    )

    def fake_extract(pdf_data, doc_type):
        payload = {
            "patient_name": patient,
            "provider_name": provider,
            "report_category": category,
            "lab_results": [
                {
                    "test_name": category,
                    "parameter": "Hemoglobin",
                    "result_value": "13.4",
                    "unit": "g/dL",
                    "reference_range": "12-16",
                    "report_date": "2026-11-27",
                    "evidence_text": "Hemoglobin 13.4 g/dL",
                    "needs_review": False,
                    "review_reason": None,
                }
            ],
            "warnings": [],
        }
        fake_client = SimpleNamespace(
            models=SimpleNamespace(
                generate_content=lambda **_kwargs: SimpleNamespace(text=json.dumps(payload))
            )
        )
        settings = Settings(
            supabase_url="https://test-project.supabase.co",
            supabase_anon_key="test-anon-key",
            gemini_api_key="test-key",
            cors_allowed_origins="http://localhost:5173",
        )
        return extract_structured_medical_data(
            pdf_data, doc_type, settings=settings, client=fake_client
        )

    monkeypatch.setattr(documents_route, "extract_structured_medical_data", fake_extract)

    res = authenticated_client.post(
        "/api/v1/documents",
        data={"profile_id": db.profile_id, "document_type": "lab_report"},
        files={"file": (filename, content_fn(), mime)},
    )
    assert res.status_code == 201
    body = res.json()
    assert body["file_name"] == filename
    assert body["display_name"] == expected_display
    assert body["storage_path"].startswith(f"test-user-123/{body['document_id']}.")
    assert body["storage_path"].endswith("." + filename.split(".")[-1].lower())

    row = db.tables["medical_documents"][0]
    assert row["file_name"] == filename
    assert row["display_name"] == expected_display
    assert row["storage_path"] == body["storage_path"]

    # Confirm and verify Dashboard, Timeline, and Comparison all expose display_name + original file_name
    confirm_res = authenticated_client.post(
        f"/api/v1/documents/{body['document_id']}/confirm",
        json={
            "records": [
                {
                    "test_name": "Hemoglobin",
                    "value": 13.4,
                    "unit": "g/dL",
                    "reference_min": 12.0,
                    "reference_max": 16.0,
                    "status": None,
                }
            ]
        },
    )
    assert confirm_res.status_code == 200

    dash = authenticated_client.get("/api/v1/dashboard/summary").json()
    src_dash = dash["recent_verified_records"][0]["source_document"]
    assert src_dash["file_name"] == filename
    assert src_dash["display_name"] == expected_display

    records = authenticated_client.get("/api/v1/records").json()
    src_tl = records["records"][0]["source_document"]
    assert src_tl["file_name"] == filename
    assert src_tl["display_name"] == expected_display


def test_failed_ai_extraction_preserves_original_filename_and_fallback_display_name(
    authenticated_client, monkeypatch
):
    from backend.services.ai_extraction_service import AiProviderError

    db = _FakeSupabase("test-user-123")
    app.dependency_overrides[get_current_user_supabase_client] = lambda: db

    def failing_ai(*_args, **_kwargs):
        raise AiProviderError("temporary outage")

    monkeypatch.setattr(documents_route, "extract_structured_medical_data", failing_ai)

    res = authenticated_client.post(
        "/api/v1/documents",
        data={"profile_id": db.profile_id, "document_type": "lab_report"},
        files={"file": ("Blood_Report_November.pdf", _pdf_bytes(), "application/pdf")},
    )
    assert res.status_code == 201
    body = res.json()
    assert body["extraction_status"] == "pending"
    assert body["file_name"] == "Blood_Report_November.pdf"
    assert body["display_name"] == "Blood_Report_November.pdf"
    row = db.tables["medical_documents"][0]
    assert row["file_name"] == "Blood_Report_November.pdf"
    assert row["display_name"] == "Blood_Report_November.pdf"


def test_edit_display_name_preserves_original_file_and_storage_path(authenticated_client):
    db = _FakeSupabase("test-user-123")
    doc_id = str(uuid4())
    storage_path = f"test-user-123/{doc_id}.pdf"
    original_bytes = _pdf_bytes()
    db.bucket.stored[storage_path] = original_bytes
    db.tables["medical_documents"].append(
        {
            "id": doc_id,
            "profile_id": db.profile_id,
            "document_type": "lab_report",
            "file_name": "049394.pdf",
            "display_name": "KR LABORATORY – Complete Blood Count",
            "storage_path": storage_path,
            "report_date": "2026-11-27",
            "extraction_status": "confirmed",
            "extracted_data": {"filename": "049394.pdf", "display_name": "KR LABORATORY – Complete Blood Count"},
        }
    )
    app.dependency_overrides[get_current_user_supabase_client] = lambda: db

    rename_res = authenticated_client.patch(
        f"/api/v1/documents/{doc_id}/display-name",
        json={"display_name": "  Apollo Hospital – Annual CBC  "},
    )
    assert rename_res.status_code == 200
    assert rename_res.json() == {
        "success": True,
        "document_id": doc_id,
        "file_name": "049394.pdf",
        "display_name": "Apollo Hospital – Annual CBC",
    }

    row = db.tables["medical_documents"][0]
    assert row["file_name"] == "049394.pdf"
    assert row["storage_path"] == storage_path
    assert row["display_name"] == "Apollo Hospital – Annual CBC"
    assert db.bucket.stored[storage_path] == original_bytes

    # Validation & ownership checks
    assert (
        authenticated_client.patch(
            f"/api/v1/documents/{doc_id}/display-name",
            json={"display_name": "   "},
        ).status_code
        == 422
    )
    other_doc_id = str(uuid4())
    db.tables["medical_documents"].append(
        {
            "id": other_doc_id,
            "profile_id": db.other_profile_id,
            "document_type": "lab_report",
            "file_name": "other.pdf",
            "storage_path": f"other-user/{other_doc_id}.pdf",
            "extraction_status": "confirmed",
        }
    )
    assert (
        authenticated_client.patch(
            f"/api/v1/documents/{other_doc_id}/display-name",
            json={"display_name": "Hacked Name"},
        ).status_code
        == 404
    )


def test_backward_compatibility_when_display_name_column_not_yet_migrated(
    authenticated_client, monkeypatch
):
    db = _FakeSupabase("test-user-123", simulate_missing_display_name=True)
    existing_doc_id = str(uuid4())
    db.tables["medical_documents"].append(
        {
            "id": existing_doc_id,
            "profile_id": db.profile_id,
            "document_type": "lab_report",
            "file_name": "049394.pdf",
            "storage_path": f"test-user-123/{existing_doc_id}.pdf",
            "report_date": "2026-11-27",
            "extraction_status": "confirmed",
            "extracted_data": {
                "filename": "049394.pdf",
                "extracted_fields": {
                    "lab_results": [{"test_name": "Complete Blood Count", "parameter": "Hemoglobin"}],
                    "medications": [],
                },
            },
        }
    )
    db.tables["health_records"].append(
        {"id": "r1", "document_id": existing_doc_id, "test_name": "Hemoglobin", "value": 13.5, "unit": "g/dL", "verified": True}
    )
    app.dependency_overrides[get_current_user_supabase_client] = lambda: db

    # Listing existing documents without display_name column falls back cleanly
    docs_res = authenticated_client.get("/api/v1/documents")
    assert docs_res.status_code == 200
    doc = docs_res.json()["documents"][0]
    assert doc["file_name"] == "049394.pdf"
    assert doc["display_name"] == "Test Patient – Complete Blood Count"

    # Renaming without display_name column updates extracted_data.display_name without crashing
    rename_res = authenticated_client.patch(
        f"/api/v1/documents/{existing_doc_id}/display-name",
        json={"display_name": "KR LABORATORY – Complete Blood Count"},
    )
    assert rename_res.status_code == 200
    assert (
        authenticated_client.get("/api/v1/documents").json()["documents"][0]["display_name"]
        == "KR LABORATORY – Complete Blood Count"
    )
    assert resolve_document_display_name({"file_name": "legacy.pdf", "extracted_data": None}) == "legacy.pdf"


def test_whatsapp_prescription_upload_library_detail_and_legacy_backfill_resolution(
    authenticated_client, monkeypatch
):
    db = _FakeSupabase("test-user-123")
    db.tables["health_profiles"][0]["full_name"] = "Sethukamal"
    app.dependency_overrides[get_current_user_supabase_client] = lambda: db

    # 1. Existing row matching user's Supabase record where display_name still has legacy 2-part
    # and another where display_name still equals the raw WhatsApp filename.
    legacy_rx_id = str(uuid4())
    stale_filename_rx_id = str(uuid4())
    db.tables["medical_documents"].extend(
        [
            {
                "id": legacy_rx_id,
                "profile_id": db.profile_id,
                "document_type": "prescription",
                "file_name": "WhatsApp Image 2026-12-15 at 12.03.16 AM.jpeg",
                "display_name": "KONGUNAD HOSPITALS PVT LTD – PRESCRIPTION FORM",
                "storage_path": f"test-user-123/{legacy_rx_id}.jpeg",
                "report_date": None,
                "extraction_status": "pending_confirmation",
                "extracted_data": {
                    "filename": "WhatsApp Image 2026-12-15 at 12.03.16 AM.jpeg",
                    "document_type": "prescription",
                    "verification_status": "pending_user_confirmation",
                    "provider_name": "KONGUNAD HOSPITALS PVT LTD",
                    "report_category": "PRESCRIPTION FORM",
                    "display_name": "KONGUNAD HOSPITALS PVT LTD – PRESCRIPTION FORM",
                    "extracted_fields": {"medications": [{"medicine_name": "T. PANTOZOL 40MG"}], "lab_results": []},
                },
            },
            {
                "id": stale_filename_rx_id,
                "profile_id": db.profile_id,
                "document_type": "prescription",
                "file_name": "WhatsApp Image 2026-12-15 at 12.03.17 AM.jpeg",
                "display_name": "WhatsApp Image 2026-12-15 at 12.03.17 AM.jpeg",
                "storage_path": f"test-user-123/{stale_filename_rx_id}.jpeg",
                "report_date": None,
                "extraction_status": "confirmed",
                "extracted_data": {
                    "filename": "WhatsApp Image 2026-12-15 at 12.03.17 AM.jpeg",
                    "document_type": "prescription",
                    "verification_status": "confirmed",
                    "patient_name": "Mrs. Vijayalakshmi",
                    "provider_name": "KONGUNAD HOSPITALS PVT LTD",
                    "report_category": "PRESCRIPTION FORM",
                    "display_name": "KONGUNAD HOSPITALS PVT LTD – PRESCRIPTION FORM",
                    "extracted_fields": {"medications": [{"medicine_name": "T. MICROFLAM P"}], "lab_results": []},
                },
            },
        ]
    )

    docs_res = authenticated_client.get("/api/v1/documents")
    assert docs_res.status_code == 200
    by_id = {doc["id"]: doc for doc in docs_res.json()["documents"]}
    assert (
        by_id[legacy_rx_id]["display_name"]
        == "Sethukamal – KONGUNAD HOSPITALS PVT LTD – Prescription"
    )
    assert by_id[legacy_rx_id]["file_name"] == "WhatsApp Image 2026-12-15 at 12.03.16 AM.jpeg"
    assert by_id[legacy_rx_id]["confirmation_status"] == "pending_confirmation"
    assert (
        by_id[stale_filename_rx_id]["display_name"]
        == "Mrs. Vijayalakshmi – KONGUNAD HOSPITALS PVT LTD – Prescription"
    )
    assert by_id[stale_filename_rx_id]["confirmation_status"] == "confirmed"

    # Detail endpoint returns the exact same top-level display_name
    detail_res = authenticated_client.get(f"/api/v1/documents/{legacy_rx_id}")
    assert detail_res.status_code == 200
    assert (
        detail_res.json()["document"]["display_name"]
        == "Sethukamal – KONGUNAD HOSPITALS PVT LTD – Prescription"
    )

    # Fresh WhatsApp JPEG prescription upload falls back to profile name if patient_name is absent
    monkeypatch.setattr(
        documents_route,
        "extract_text_from_image",
        lambda arr, fname: extract_text_from_image(
            arr,
            fname,
            engine=SimpleNamespace(
                predict=lambda _img: [SimpleNamespace(json={"res": {"rec_texts": ["KONGUNAD HOSPITALS PVT LTD PRESCRIPTION FORM"]}})]
            ),
        ),
    )

    def fake_rx_extract(pdf_data, doc_type):
        payload = {
            "patient_name": None,
            "provider_name": "KONGUNAD HOSPITALS PVT LTD",
            "report_category": "PRESCRIPTION FORM",
            "medications": [
                {
                    "medicine_name": "T. PANTOZOL 40mg",
                    "dosage": "40mg",
                    "frequency": "1-0-1",
                    "duration": "10 days",
                    "instructions": "Before food",
                    "evidence_text": "T. PANTOZOL 40mg",
                    "needs_review": False,
                    "review_reason": None,
                }
            ],
            "warnings": [],
        }
        fake_client = SimpleNamespace(
            models=SimpleNamespace(
                generate_content=lambda **_kwargs: SimpleNamespace(text=json.dumps(payload))
            )
        )
        settings = Settings(
            supabase_url="https://test-project.supabase.co",
            supabase_anon_key="test-anon-key",
            gemini_api_key="test-key",
            cors_allowed_origins="http://localhost:5173",
        )
        return extract_structured_medical_data(
            pdf_data, doc_type, settings=settings, client=fake_client
        )

    monkeypatch.setattr(documents_route, "extract_structured_medical_data", fake_rx_extract)

    upload_res = authenticated_client.post(
        "/api/v1/documents",
        data={"profile_id": db.profile_id, "document_type": "prescription"},
        files={"file": ("WhatsApp Image 2026-12-15 at 12.03.18 AM.jpeg", _img_bytes("JPEG"), "image/jpeg")},
    )
    assert upload_res.status_code == 201
    uploaded = upload_res.json()
    assert uploaded["file_name"] == "WhatsApp Image 2026-12-15 at 12.03.18 AM.jpeg"
    assert uploaded["display_name"] == "Sethukamal – KONGUNAD HOSPITALS PVT LTD – Prescription"

    # Manual edit persists and survives subsequent Library refreshes without altering file_name/storage_path
    rename_res = authenticated_client.patch(
        f"/api/v1/documents/{uploaded['document_id']}/display-name",
        json={"display_name": "Sethukamal – Ortho Follow-up Rx"},
    )
    assert rename_res.status_code == 200
    refreshed = authenticated_client.get("/api/v1/documents").json()["documents"]
    refreshed_row = next(d for d in refreshed if d["id"] == uploaded["document_id"])
    assert refreshed_row["display_name"] == "Sethukamal – Ortho Follow-up Rx"
    assert refreshed_row["file_name"] == "WhatsApp Image 2026-12-15 at 12.03.18 AM.jpeg"
    assert refreshed_row["storage_path"] == uploaded["storage_path"]

