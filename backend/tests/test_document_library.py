from __future__ import annotations

import io
from types import SimpleNamespace
from uuid import uuid4

from PIL import Image

from backend.dependencies.auth import get_authenticated_user, get_current_user_supabase_client
from backend.main import app
from backend.routes import documents as documents_route
from backend.schemas.documents import (
    ExtractedMedicalFields,
    LabTestResult,
    StructuredExtractionData,
)
from backend.services.image_extractor import extract_text_from_image


def _png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (60, 40), (255, 255, 255)).save(buf, format="PNG")
    return buf.getvalue()


def _jpg_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (60, 40), (255, 255, 255)).save(buf, format="JPEG")
    return buf.getvalue()


class _FakeStorageBucket:
    def __init__(self, initial: dict[str, bytes] | None = None) -> None:
        self.stored: dict[str, bytes] = dict(initial or {})

    def upload(self, path, data, file_options=None):
        self.stored[path] = data
        return SimpleNamespace(path=path)

    def download(self, path):
        if path not in self.stored:
            raise FileNotFoundError(path)
        return self.stored[path]

    def list(self, prefix=""):
        items = []
        clean_prefix = prefix.rstrip("/") + "/" if prefix else ""
        for path in self.stored:
            if not clean_prefix or path.startswith(clean_prefix):
                items.append({"name": path[len(clean_prefix) :]})
        return items

    def remove(self, paths):
        for path in paths:
            self.stored.pop(path, None)


class _FakeStorage:
    def __init__(self, bucket: _FakeStorageBucket) -> None:
        self.bucket = bucket

    def from_(self, _name):
        return self.bucket


class _FakeQuery:
    def __init__(self, rows: list[dict]) -> None:
        self.rows = rows
        self.filters: list[tuple[str, str, object]] = []
        self.insert_payload = None
        self.update_payload = None
        self.exact_count = False
        self.start = 0
        self.end = 999

    def select(self, *_args, count=None):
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

    def range(self, start, end):
        self.start = start
        self.end = end
        return self

    def insert(self, payload):
        self.insert_payload = payload
        return self

    def update(self, payload):
        self.update_payload = payload
        return self

    def execute(self):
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
        sliced = matched[self.start : self.end + 1]
        return SimpleNamespace(data=sliced, count=len(matched) if self.exact_count else None)


class _FakeSupabase:
    def __init__(self, user_id: str, other_user_id: str) -> None:
        self.user_id = user_id
        self.other_user_id = other_user_id
        self.p1 = str(uuid4())
        self.p2 = str(uuid4())
        self.p_other = str(uuid4())
        self.bucket = _FakeStorageBucket()
        self.storage = _FakeStorage(self.bucket)
        self.tables = {
            "health_profiles": [
                {"id": self.p1, "user_id": user_id, "full_name": "Primary Profile"},
                {"id": self.p2, "user_id": user_id, "full_name": "Secondary Profile"},
                {"id": self.p_other, "user_id": other_user_id, "full_name": "Other User"},
            ],
            "medical_documents": [],
            "health_records": [],
            "prescription_items": [],
        }

    def table(self, name):
        return _FakeQuery(self.tables[name])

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
                {
                    "id": f"rec-{doc_id}-{idx}",
                    "document_id": doc_id,
                    "verified": True,
                    "created_at": "2026-08-01T10:00:00Z",
                    **rec,
                }
            )
        return SimpleNamespace(
            execute=lambda: SimpleNamespace(
                data={"status": "confirmed", "records_inserted": len(records)}
            )
        )


def test_document_library_lists_owned_documents_and_enforces_isolation(client):
    user_id = "test-user-123"
    other_id = "other-user-999"
    db = _FakeSupabase(user_id, other_id)

    doc_pending = str(uuid4())
    doc_review = str(uuid4())
    doc_other = str(uuid4())

    db.bucket.stored[f"{user_id}/{doc_pending}.pdf"] = b"%PDF-1.4 pending"
    db.bucket.stored[f"{user_id}/{doc_review}.png"] = _png_bytes()
    db.bucket.stored[f"{other_id}/{doc_other}.jpg"] = _jpg_bytes()

    db.tables["medical_documents"].extend(
        [
            {
                "id": doc_pending,
                "profile_id": db.p1,
                "document_type": "lab_report",
                "file_name": "june-lab.pdf",
                "storage_path": f"{user_id}/{doc_pending}.pdf",
                "report_date": None,
                "extraction_status": "pending",
                "extracted_data": None,
                "created_at": "2026-06-10T09:00:00Z",
            },
            {
                "id": doc_review,
                "profile_id": db.p2,
                "document_type": "lab_report",
                "file_name": "aug-scan.png",
                "storage_path": f"{user_id}/{doc_review}.png",
                "report_date": "2026-08-12",
                "extraction_status": "pending_confirmation",
                "extracted_data": {
                    "filename": "aug-scan.png",
                    "document_type": "lab_report",
                    "extraction_status": "needs_review",
                    "verification_status": "pending_user_confirmation",
                    "total_pages": 1,
                    "ocr_required": True,
                    "ocr_required_pages": [1],
                    "ocr_failed_pages": [],
                    "extracted_fields": {"lab_results": [], "medications": []},
                    "warnings": [],
                },
                "created_at": "2026-08-12T10:00:00Z",
            },
            {
                "id": doc_other,
                "profile_id": db.p_other,
                "document_type": "lab_report",
                "file_name": "secret.jpg",
                "storage_path": f"{other_id}/{doc_other}.jpg",
                "report_date": "2026-08-15",
                "extraction_status": "confirmed",
                "extracted_data": None,
                "created_at": "2026-08-15T10:00:00Z",
            },
        ]
    )

    # Unauthenticated request rejected
    assert client.get("/api/v1/documents").status_code == 401

    app.dependency_overrides[get_authenticated_user] = lambda: {"id": user_id}
    app.dependency_overrides[get_current_user_supabase_client] = lambda: db

    res = client.get("/api/v1/documents")
    assert res.status_code == 200
    body = res.json()
    assert body["count"] == 2
    assert {d["id"] for d in body["documents"]} == {doc_pending, doc_review}
    assert body["status_counts"] == {
        "pending_confirmation": 1,
        "pending_extraction": 1,
    }

    by_id = {d["id"]: d for d in body["documents"]}
    assert by_id[doc_pending]["file_format"] == "PDF"
    assert by_id[doc_pending]["lifecycle_stage"] == "Uploaded"
    assert by_id[doc_pending]["can_retry_extraction"] is True
    assert by_id[doc_pending]["comparison_eligible"] is False

    assert by_id[doc_review]["file_format"] == "PNG"
    assert by_id[doc_review]["lifecycle_stage"] == "Pending confirmation"
    assert by_id[doc_review]["can_resume_review"] is True
    assert "confirmation" in by_id[doc_review]["comparison_ineligible_reason"].lower()

    # Profile filtering and invalid profile rejection
    res_p1 = client.get(f"/api/v1/documents?profile_id={db.p1}")
    assert res_p1.status_code == 200
    assert [d["id"] for d in res_p1.json()["documents"]] == [doc_pending]
    assert client.get(f"/api/v1/documents?profile_id={db.p_other}").status_code == 404

    # Original file streaming & cross-user isolation
    file_res = client.get(f"/api/v1/documents/{doc_review}/file")
    assert file_res.status_code == 200
    assert file_res.headers["content-type"] == "image/png"
    assert "private" in file_res.headers["cache-control"]
    assert file_res.content.startswith(b"\x89PNG\r\n\x1a\n")

    assert client.get(f"/api/v1/documents/{doc_other}").status_code == 404
    assert client.get(f"/api/v1/documents/{doc_other}/file").status_code == 404


def test_document_recovery_repairs_storage_link_and_inconsistent_statuses(authenticated_client):
    user_id = "test-user-123"
    db = _FakeSupabase(user_id, "other-user")
    app.dependency_overrides[get_current_user_supabase_client] = lambda: db

    doc_unlinked_verified = str(uuid4())
    doc_broken_pending = str(uuid4())

    db.bucket.stored[f"{user_id}/{doc_unlinked_verified}.jpg"] = _jpg_bytes()
    db.bucket.stored[f"{user_id}/{doc_broken_pending}.png"] = _png_bytes()

    db.tables["medical_documents"].extend(
        [
            {
                "id": doc_unlinked_verified,
                "profile_id": db.p1,
                "document_type": "lab_report",
                "file_name": "relinked.jpg",
                "storage_path": None,  # missing storage_path
                "report_date": "2026-07-01",
                "extraction_status": "pending_confirmation",  # out of sync with verified records
                "extracted_data": {"verification_status": "pending_user_confirmation"},
                "created_at": "2026-07-01T10:00:00Z",
            },
            {
                "id": doc_broken_pending,
                "profile_id": db.p1,
                "document_type": "lab_report",
                "file_name": "broken.png",
                "storage_path": f"{user_id}/{doc_broken_pending}.png",
                "report_date": None,
                "extraction_status": "pending_confirmation",
                "extracted_data": None,  # invalid/missing extracted_data
                "created_at": "2026-07-02T10:00:00Z",
            },
        ]
    )
    db.tables["health_records"].append(
        {
            "id": "rec-1",
            "document_id": doc_unlinked_verified,
            "test_name": "Hemoglobin",
            "value": 13.5,
            "unit": "g/dL",
            "verified": True,
        }
    )

    rec1 = authenticated_client.post(f"/api/v1/documents/{doc_unlinked_verified}/recover")
    assert rec1.status_code == 200
    body1 = rec1.json()
    assert len(body1["actions_taken"]) == 3
    assert body1["document"]["has_original_file"] is True
    assert body1["document"]["confirmation_status"] == "confirmed"
    assert body1["document"]["comparison_eligible"] is True
    assert body1["document"]["display_name"] == "relinked.jpg"

    rec2 = authenticated_client.post(f"/api/v1/documents/{doc_broken_pending}/recover")
    assert rec2.status_code == 200
    body2 = rec2.json()
    assert body2["document"]["extraction_status"] == "pending"
    assert body2["document"]["confirmation_status"] == "pending_extraction"
    assert body2["document"]["can_retry_extraction"] is True


def test_full_end_to_end_lifecycle_upload_confirm_dashboard_records_comparison(
    authenticated_client, monkeypatch
):
    user_id = "test-user-123"
    db = _FakeSupabase(user_id, "other-user")
    app.dependency_overrides[get_current_user_supabase_client] = lambda: db

    def make_fake_ai(report_date_str: str, hb_val: str):
        def _fake_ai(pdf_data, doc_type):
            return StructuredExtractionData(
                filename=pdf_data.filename,
                document_type=doc_type,
                extraction_status="needs_review",
                verification_status="pending_user_confirmation",
                total_pages=1,
                ocr_required=True,
                ocr_required_pages=[1],
                ocr_failed_pages=[],
                extracted_fields=ExtractedMedicalFields(
                    lab_results=[
                        LabTestResult(
                            test_name="CBC",
                            parameter="Hemoglobin",
                            result_value=hb_val,
                            unit="g/dL",
                            reference_range="12-16",
                            report_date=report_date_str,
                            evidence_text=f"Hemoglobin {hb_val} g/dL",
                            needs_review=False,
                            review_reason=None,
                        )
                    ]
                ),
                warnings=[],
            )
        return _fake_ai

    monkeypatch.setattr(
        documents_route,
        "extract_text_from_image",
        lambda arr, fname: extract_text_from_image(
            arr, fname, engine=SimpleNamespace(predict=lambda _img: [SimpleNamespace(json={"res": {"rec_texts": ["Hemoglobin 12.5 g/dL"]}})])
        ),
    )

    # 1. Upload JPG (June)
    monkeypatch.setattr(documents_route, "extract_structured_medical_data", make_fake_ai("2026-06-15", "12.5"))
    up1 = authenticated_client.post(
        "/api/v1/documents",
        data={"profile_id": db.p1, "document_type": "lab_report"},
        files={"file": ("june.jpg", _jpg_bytes(), "image/jpeg")},
    )
    assert up1.status_code == 201
    doc1_id = up1.json()["document_id"]

    # 2. Upload PNG (August)
    monkeypatch.setattr(documents_route, "extract_structured_medical_data", make_fake_ai("2026-08-20", "14.0"))
    up2 = authenticated_client.post(
        "/api/v1/documents",
        data={"profile_id": db.p1, "document_type": "lab_report"},
        files={"file": ("august.png", _png_bytes(), "image/png")},
    )
    assert up2.status_code == 201
    doc2_id = up2.json()["document_id"]

    # Dashboard before confirmation: 2 documents, 0 verified records
    dash_before = authenticated_client.get("/api/v1/dashboard/summary").json()
    assert dash_before["total_medical_documents"] == 2
    assert dash_before["total_verified_records"] == 0
    assert dash_before["latest_report_date"] is None

    # Confirm both
    c1 = authenticated_client.post(
        f"/api/v1/documents/{doc1_id}/confirm",
        json={"records": [{"test_name": "Hemoglobin", "value": 12.5, "unit": "g/dL", "reference_min": None, "reference_max": None, "status": None}]},
    )
    assert c1.status_code == 200
    c2 = authenticated_client.post(
        f"/api/v1/documents/{doc2_id}/confirm",
        json={"records": [{"test_name": "Hemoglobin", "value": 14.0, "unit": "g/dL", "reference_min": None, "reference_max": None, "status": None}]},
    )
    assert c2.status_code == 200

    # Dashboard after confirmation
    dash_after = authenticated_client.get("/api/v1/dashboard/summary").json()
    assert dash_after["total_medical_documents"] == 2
    assert dash_after["total_verified_records"] == 2
    assert dash_after["latest_report_date"] == "2026-08-20"

    # Document library shows both confirmed and comparison-eligible
    docs = authenticated_client.get("/api/v1/documents").json()["documents"]
    assert all(d["comparison_eligible"] is True for d in docs)

    # Timeline / records endpoint
    recs = authenticated_client.get("/api/v1/records").json()
    assert recs["count"] == 2

    # Report comparison between the two image uploads
    cmp_res = authenticated_client.get(
        f"/api/v1/comparison?previous_document_id={doc1_id}&latest_document_id={doc2_id}"
    )
    assert cmp_res.status_code == 200
    cmp_body = cmp_res.json()
    assert cmp_body["comparisons"][0]["kind"] == "matched"
    assert cmp_body["comparisons"][0]["difference"] == 1.5
