from __future__ import annotations

import json
from types import SimpleNamespace
from uuid import uuid4

import pytest

from backend.config import Settings
from backend.dependencies.auth import get_current_user_supabase_client
from backend.main import app
from backend.schemas.documents import ExtractedPage, PdfExtractionData
from backend.services.ai_extraction_service import extract_structured_medical_data
from backend.services.lab_normalization import (
    normalize_lab_result_fields,
    normalize_ocr_unit,
    parse_plain_numeric,
)


class _FakeQuery:
    def __init__(self, rows: list[dict]) -> None:
        self.rows = rows
        self.filters: list[tuple[str, str, object]] = []
        self.update_payload = None
        self.exact_count = False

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

    def range(self, _start, _end):
        return self

    def update(self, payload):
        self.update_payload = payload
        return self

    def execute(self):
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
    def __init__(self, user_id: str) -> None:
        self.user_id = user_id
        self.profile_id = str(uuid4())
        self.tables = {
            "health_profiles": [{"id": self.profile_id, "user_id": user_id, "full_name": "Patient"}],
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
        doc = next(d for d in self.tables["medical_documents"] if d["id"] == doc_id)
        if doc.get("extraction_status") == "confirmed":
            def _already():
                err = Exception("Document already confirmed")
                err.code = "P0001"
                raise err
            return SimpleNamespace(execute=_already)

        doc["extraction_status"] = "confirmed"
        if isinstance(doc.get("extracted_data"), dict):
            doc["extracted_data"]["verification_status"] = "confirmed"
        for idx, rec in enumerate(records):
            self.tables["health_records"].append(
                {"id": f"rec-{doc_id}-{idx}", "document_id": doc_id, "verified": True, **rec}
            )
        return SimpleNamespace(
            execute=lambda: SimpleNamespace(
                data={"status": "confirmed", "records_inserted": len(records)}
            )
        )


def test_parse_plain_numeric_accepts_zero_and_decimals_and_rejects_embedded_units():
    assert parse_plain_numeric("0.5") == 0.5
    assert parse_plain_numeric(0.5) == 0.5
    assert parse_plain_numeric("0") == 0.0
    assert parse_plain_numeric("4800") == 4800.0
    assert parse_plain_numeric("4.89") == 4.89
    assert parse_plain_numeric("90 mg/dL") is None
    assert parse_plain_numeric("Negative") is None
    assert parse_plain_numeric(None) is None


def test_ocr_unit_normalization_only_corrects_zero_percent_artifact():
    unit, warn = normalize_ocr_unit("0%")
    assert unit == "%"
    assert warn is not None

    unit2, warn2 = normalize_ocr_unit("10%")
    assert unit2 == "10%"
    assert warn2 is None

    unit3, warn3 = normalize_ocr_unit("cells/cumm")
    assert unit3 == "cells/cumm"
    assert warn3 is None


def test_normalize_lab_result_separates_flags_ocr_units_textual_and_preserves_evidence():
    # 40.9 0% -> value: 40.9, unit: %
    pcv = normalize_lab_result_fields(
        {
            "parameter": "PCV",
            "result_value": "40.9 0%",
            "unit": None,
            "evidence_text": "PCV 40.9 0%",
        }
    )
    assert pcv["result_value"] == "40.9"
    assert pcv["unit"] == "%"
    assert pcv["evidence_text"] == "PCV 40.9 0%"
    assert pcv["needs_review"] is True

    # 34.8 L 0% -> value: 34.8, flag: L, unit: %
    neut = normalize_lab_result_fields(
        {
            "parameter": "NEUTROPHILS",
            "result_value": "34.8 L 0%",
            "unit": None,
            "evidence_text": "NEUTROPHILS 34.8 L 0%",
        }
    )
    assert neut["result_value"] == "34.8"
    assert neut["flag"] == "L"
    assert neut["unit"] == "%"
    assert neut["evidence_text"] == "NEUTROPHILS 34.8 L 0%"

    # 47.8 H with unit "0%" -> value: 47.8, flag: H, unit: %
    lymph = normalize_lab_result_fields(
        {
            "parameter": "LYMPHOCYTES",
            "result_value": "47.8 H",
            "unit": "0%",
            "evidence_text": "LYMPHOCYTES 47.8 H 0%",
        }
    )
    assert lymph["result_value"] == "47.8"
    assert lymph["flag"] == "H"
    assert lymph["unit"] == "%"

    # 105000 L cells/cumm
    plt = normalize_lab_result_fields(
        {
            "parameter": "PLATELET COUNT",
            "result_value": "105000 L",
            "unit": "cells/cumm",
            "evidence_text": "PLATELET COUNT 105000 L cells/cumm",
        }
    )
    assert plt["result_value"] == "105000"
    assert plt["flag"] == "L"
    assert plt["unit"] == "cells/cumm"

    # BASOPHIL 0.5 with missing unit & missing reference range
    baso = normalize_lab_result_fields(
        {
            "parameter": "BASOPHIL",
            "result_value": "0.5",
            "unit": None,
            "reference_range": None,
            "evidence_text": "BASOPHIL 0.5",
        }
    )
    assert baso["result_value"] == "0.5"
    assert baso["unit"] is None
    assert baso["reference_min"] is None
    assert baso["reference_max"] is None

    # Textual results
    neg = normalize_lab_result_fields({"parameter": "Urine Sugar", "result_value": "Negative"})
    assert neg["result_value"] is None
    assert neg["flag"] == "Negative"

    not_present = normalize_lab_result_fields({"parameter": "Ketones", "result_value": "Not Present"})
    assert not_present["result_value"] is None
    assert not_present["flag"] == "Not Present"


def test_ai_extraction_applies_deterministic_lab_normalization():
    payload = {
        "provider_name": "KR LABORATORY",
        "report_category": "Complete Blood Count",
        "lab_results": [
            {
                "test_name": "CBC",
                "parameter": "NEUTROPHILS",
                "result_value": "34.8 L",
                "unit": "0%",
                "reference_range": "40 - 75",
                "flag": None,
                "report_date": "2026-08-10",
                "evidence_text": "NEUTROPHILS 34.8 L 0%",
                "needs_review": False,
                "review_reason": None,
            },
            {
                "test_name": "CBC",
                "parameter": "BASOPHIL",
                "result_value": "0.5",
                "unit": None,
                "reference_range": None,
                "flag": None,
                "report_date": "2026-08-10",
                "evidence_text": "BASOPHIL 0.5",
                "needs_review": False,
                "review_reason": None,
            },
        ],
        "warnings": [],
    }
    fake_client = SimpleNamespace(
        models=SimpleNamespace(
            generate_content=lambda **_kwargs: SimpleNamespace(text=json.dumps(payload))
        )
    )
    pdf_data = PdfExtractionData(
        filename="cbc.jpg",
        total_pages=1,
        extraction_status="completed",
        ocr_required=True,
        pages=[ExtractedPage(page_number=1, text="CBC", ocr_required=True, ocr_status="completed")],
    )
    settings = Settings(
        supabase_url="https://test-project.supabase.co",
        supabase_anon_key="test-anon-key",
        gemini_api_key="test-key",
        cors_allowed_origins="http://localhost:5173",
    )
    result = extract_structured_medical_data(pdf_data, "lab_report", settings=settings, client=fake_client)
    neut, baso = result.extracted_fields.lab_results
    assert neut.result_value == "34.8"
    assert neut.unit == "%"
    assert neut.flag == "L"
    assert neut.reference_min == 40.0
    assert neut.reference_max == 75.0
    assert neut.evidence_text == "NEUTROPHILS 34.8 L 0%"
    assert baso.result_value == "0.5"
    assert baso.unit is None


def test_review_corrections_partial_confirm_idempotency_and_comparison_integration(
    authenticated_client,
):
    db = _FakeSupabase("test-user-123")
    app.dependency_overrides[get_current_user_supabase_client] = lambda: db

    doc1_id = str(uuid4())
    doc2_id = str(uuid4())
    # Earlier confirmed baseline report (June)
    db.tables["medical_documents"].append(
        {
            "id": doc1_id,
            "profile_id": db.profile_id,
            "document_type": "lab_report",
            "file_name": "june_cbc.pdf",
            "display_name": "KR LABORATORY – Complete Blood Count",
            "storage_path": f"test-user-123/{doc1_id}.pdf",
            "report_date": "2026-06-10",
            "extraction_status": "confirmed",
            "extracted_data": {"verification_status": "confirmed"},
        }
    )
    db.tables["health_records"].extend(
        [
            {"id": "j1", "document_id": doc1_id, "test_name": "HAEMOGLOBIN", "value": 12.6, "unit": "gm/dl", "verified": True},
            {"id": "j2", "document_id": doc1_id, "test_name": "NEUTROPHILS", "value": 50.0, "unit": "%", "verified": True},
        ]
    )

    # New pending JPEG extraction containing 0.5 BASOPHIL (no unit/ref), 0%, H/L flags, textual result, and 1 unreadable row
    db.tables["medical_documents"].append(
        {
            "id": doc2_id,
            "profile_id": db.profile_id,
            "document_type": "lab_report",
            "file_name": "aug_cbc.jpg",
            "display_name": "KR LABORATORY – Complete Blood Count",
            "storage_path": f"test-user-123/{doc2_id}.jpg",
            "report_date": "2026-08-15",
            "extraction_status": "pending_confirmation",
            "extracted_data": {
                "filename": "aug_cbc.jpg",
                "document_type": "lab_report",
                "extraction_status": "needs_review",
                "verification_status": "pending_user_confirmation",
                "total_pages": 1,
                "ocr_required": True,
                "ocr_required_pages": [1],
                "ocr_failed_pages": [],
                "extracted_fields": {
                    "lab_results": [
                        {"test_name": "CBC", "parameter": "HAEMOGLOBIN", "result_value": "13.6", "unit": "gm/dl", "reference_range": "13 - 17", "evidence_text": "HAEMOGLOBIN 13.6 gm/dl", "needs_review": False, "review_reason": None},
                        {"test_name": "CBC", "parameter": "NEUTROPHILS", "result_value": "34.8 L", "unit": "0%", "reference_range": "40 - 75", "evidence_text": "NEUTROPHILS 34.8 L 0%", "needs_review": True, "review_reason": None},
                        {"test_name": "CBC", "parameter": "BASOPHIL", "result_value": "0.5", "unit": None, "reference_range": None, "evidence_text": "BASOPHIL 0.5", "needs_review": False, "review_reason": None},
                        {"test_name": "CBC", "parameter": "Urine Sugar", "result_value": "Negative", "unit": None, "reference_range": None, "evidence_text": "Urine Sugar Negative", "needs_review": False, "review_reason": None},
                        {"test_name": "CBC", "parameter": "UNREADABLE_ROW", "result_value": "???", "unit": None, "reference_range": None, "evidence_text": "UNREADABLE_ROW ???", "needs_review": True, "review_reason": "Illegible"},
                    ],
                    "medications": [],
                },
                "warnings": [],
            },
        }
    )

    # Reading detail normalizes existing pending rows cleanly
    detail = authenticated_client.get(f"/api/v1/documents/{doc2_id}").json()
    neut_detail = detail["extraction"]["extracted_fields"]["lab_results"][1]
    assert neut_detail["result_value"] == "34.8"
    assert neut_detail["unit"] == "%"
    assert neut_detail["flag"] == "L"

    # Save corrections keeping 4 valid rows (including BASOPHIL 0.5 without unit/ref and Negative textual result)
    # and excluding the 1 unreadable row so it stays preserved in extracted_data
    corrections = [
        {"test_name": "HAEMOGLOBIN", "value": 13.6, "unit": "gm/dl", "reference_range": "13 - 17", "reference_min": 13.0, "reference_max": 17.0, "status": None, "excluded": False, "source_index": 0},
        {"test_name": "NEUTROPHILS", "value": 34.8, "unit": "%", "reference_range": "40 - 75", "reference_min": 40.0, "reference_max": 75.0, "status": "L", "excluded": False, "source_index": 1},
        {"test_name": "BASOPHIL", "value": 0.5, "unit": None, "reference_range": None, "reference_min": None, "reference_max": None, "status": None, "excluded": False, "source_index": 2},
        {"test_name": "Urine Sugar", "value": None, "unit": None, "reference_range": None, "reference_min": None, "reference_max": None, "status": "Negative", "excluded": False, "source_index": 3},
        {"test_name": "UNREADABLE_ROW", "value": None, "unit": None, "reference_range": None, "reference_min": None, "reference_max": None, "status": None, "excluded": True, "source_index": 4},
    ]
    patch_res = authenticated_client.patch(
        f"/api/v1/documents/{doc2_id}/lab-results",
        json={"results": corrections},
    )
    assert patch_res.status_code == 200
    saved_extraction = patch_res.json()["extraction"]
    assert saved_extraction["extracted_fields"]["lab_results"][1]["evidence_text"] == "NEUTROPHILS 34.8 L 0%"
    assert saved_extraction["extracted_fields"]["lab_results"][4]["excluded"] is True

    # Confirm the 4 eligible records
    confirm_payload = {
        "records": [
            {"test_name": "HAEMOGLOBIN", "value": 13.6, "unit": "gm/dl", "reference_min": 13.0, "reference_max": 17.0, "status": None},
            {"test_name": "NEUTROPHILS", "value": 34.8, "unit": "%", "reference_min": 40.0, "reference_max": 75.0, "status": "L"},
            {"test_name": "BASOPHIL", "value": 0.5, "unit": None, "reference_min": None, "reference_max": None, "status": None},
            {"test_name": "Urine Sugar", "value": None, "unit": None, "reference_min": None, "reference_max": None, "status": "Negative"},
        ]
    }
    conf_res = authenticated_client.post(f"/api/v1/documents/{doc2_id}/confirm", json=confirm_payload)
    assert conf_res.status_code == 200
    assert conf_res.json()["status"] == "confirmed"
    assert conf_res.json()["records_inserted"] == 4
    assert conf_res.json()["pending_excluded_count"] == 1

    # Duplicate confirmation attempt is idempotent and creates no duplicate records
    dup_res = authenticated_client.post(f"/api/v1/documents/{doc2_id}/confirm", json=confirm_payload)
    assert dup_res.status_code == 200
    assert dup_res.json()["status"] == "already_confirmed"
    assert dup_res.json()["records_inserted"] == 0

    # Original extraction backup & excluded row remain preserved
    doc2_row = next(d for d in db.tables["medical_documents"] if d["id"] == doc2_id)
    assert len(doc2_row["extracted_data"]["original_lab_results"]) == 5

    # Compare confirmed June report vs August JPEG report
    cmp_res = authenticated_client.get(
        f"/api/v1/comparison?previous_document_id={doc1_id}&latest_document_id={doc2_id}"
    )
    assert cmp_res.status_code == 200
    by_name = {row["test_name"]: row for row in cmp_res.json()["comparisons"]}
    assert by_name["HAEMOGLOBIN"]["kind"] == "matched"
    assert by_name["HAEMOGLOBIN"]["difference"] == 1.0
    assert by_name["NEUTROPHILS"]["kind"] == "matched"
    assert by_name["NEUTROPHILS"]["difference"] == -15.2
    assert by_name["BASOPHIL"]["kind"] == "latest_only"
    assert by_name["BASOPHIL"]["previous"] == []
    assert by_name["BASOPHIL"]["latest"][0]["value"] == 0.5
