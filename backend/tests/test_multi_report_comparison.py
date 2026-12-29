from __future__ import annotations

from datetime import date
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.dependencies.auth import get_authenticated_user, get_current_user_supabase_client
from backend.main import app
from backend.services.reference_range_service import (
    DATASET_POLICY_NOTE,
    resolve_reference_range,
)
from backend.tests.test_family_profiles import _FakeSupabase

USER_A = "11111111-1111-4111-8111-111111111111"
USER_B = "22222222-2222-4222-8222-222222222222"


def _setup_multi_report_fixture():
    db = _FakeSupabase()
    p_adult_female = str(uuid4())
    p_father = str(uuid4())
    p_other_user = str(uuid4())

    db.tables["health_profiles"].extend(
        [
            {
                "id": p_adult_female,
                "user_id": USER_A,
                "full_name": "Karthiyayini",
                "relationship": "mother",
                "date_of_birth": "1973-05-10",
                "sex_category": "female",
            },
            {
                "id": p_father,
                "user_id": USER_A,
                "full_name": "Sethu",
                "relationship": "father",
                "date_of_birth": "1968-01-15",
                "sex_category": "male",
            },
            {
                "id": p_other_user,
                "user_id": USER_B,
                "full_name": "External User",
                "relationship": "self",
            },
        ]
    )

    dates = ["2026-06-10", "2026-07-12", "2026-08-14", "2026-09-18", "2026-10-20"]
    doc_ids = [str(uuid4()) for _ in dates]
    for idx, (did, rep_date) in enumerate(zip(doc_ids, dates), start=1):
        db.tables["medical_documents"].append(
            {
                "id": did,
                "profile_id": p_adult_female,
                "document_type": "lab_report",
                "file_name": f"cbc_{idx}.pdf",
                "display_name": f"Karthiyayini – Lab {idx} – CBC",
                "report_date": rep_date,
                "extraction_status": "confirmed",
            }
        )

    # 5-report longitudinal data:
    # - Haemoglobin (aliases Hb/HGB/Haemoglobin + g/L conversion on report 3): 11.2, 11.8, 121 g/L (12.1 g/dL), 11.9, 13.0 -> fluctuating (+1.8 g/dL, +16.1%)
    # - WBC Count (alias TLC): 5000, 5600, 6200, 6900, 7400 -> increasing
    # - Platelet Count (unit conversion x1000/cu.mm -> cells/cu mm): 320, 290, 260, 230, 210 -> decreasing
    # - MCV: 88.0 across all 5 -> stable
    # - Fasting Blood Glucose (zero baseline on report 1): 0, 92 on reports 1 & 2
    # - Sodium: incompatible units mmol/L vs mg/L across reports 1 & 2
    hb_names = ["Hb", "HGB", "Haemoglobin", "Hemoglobin", "HAEMOGLOBIN"]
    hb_vals = [(11.2, "g/dL"), (11.8, "g/dL"), (121.0, "g/L"), (11.9, "g/dL"), (13.0, "g/dL")]
    wbc_vals = [5000, 5600, 6200, 6900, 7400]
    plt_vals = [320, 290, 260, 230, 210]

    for idx, did in enumerate(doc_ids):
        hb_val, hb_unit = hb_vals[idx]
        db.tables["health_records"].extend(
            [
                {
                    "id": f"hb-{idx}",
                    "document_id": did,
                    "test_name": hb_names[idx],
                    "value": hb_val,
                    "unit": hb_unit,
                    "reference_min": (12.0 if idx < 4 else 11.5) if idx != 1 else None,
                    "reference_max": (15.5 if idx < 4 else 16.0) if idx != 1 else None,
                    "verified": True,
                },
                {
                    "id": f"wbc-{idx}",
                    "document_id": did,
                    "test_name": "TLC" if idx % 2 else "WBC Count",
                    "value": wbc_vals[idx],
                    "unit": "cells/cu mm",
                    "reference_min": 4000,
                    "reference_max": 11000,
                    "verified": True,
                },
                {
                    "id": f"plt-{idx}",
                    "document_id": did,
                    "test_name": "PLT" if idx % 2 else "Platelet Count",
                    "value": plt_vals[idx],
                    "unit": "x1000/cu.mm",
                    "reference_min": 150,
                    "reference_max": 450,
                    "verified": True,
                },
                {
                    "id": f"mcv-{idx}",
                    "document_id": did,
                    "test_name": "MCV",
                    "value": 88.0,
                    "unit": "fL",
                    "reference_min": 80,
                    "reference_max": 100,
                    "verified": True,
                },
            ]
        )
        # Missing analyte on some reports (present only in reports 0 and 4)
        if idx in {0, 4}:
            db.tables["health_records"].append(
                {
                    "id": f"rbc-{idx}",
                    "document_id": did,
                    "test_name": "Red Blood Cell Count" if idx == 0 else "RBC",
                    "value": 4.2 + idx * 0.1,
                    "unit": "millions/cumm",
                    "verified": True,
                }
            )

    # Zero-baseline glucose on doc 0 and doc 1
    db.tables["health_records"].extend(
        [
            {"id": "glu-0", "document_id": doc_ids[0], "test_name": "Fasting Blood Glucose", "value": 0, "unit": "mg/dL", "verified": True},
            {"id": "glu-1", "document_id": doc_ids[1], "test_name": "Fasting Glucose", "value": 92, "unit": "mg/dL", "verified": True},
            # Incompatible Sodium units across doc 0 and doc 1
            {"id": "na-0", "document_id": doc_ids[0], "test_name": "Sodium", "value": 140, "unit": "mmol/L", "verified": True},
            {"id": "na-1", "document_id": doc_ids[1], "test_name": "Sodium", "value": 3220, "unit": "mg/L", "verified": True},
        ]
    )

    # Add undated, pending, other-profile, outside-range documents
    doc_undated = str(uuid4())
    doc_pending = str(uuid4())
    doc_father = str(uuid4())
    doc_other = str(uuid4())
    db.tables["medical_documents"].extend(
        [
            {"id": doc_undated, "profile_id": p_adult_female, "document_type": "lab_report", "file_name": "undated.pdf", "report_date": None, "extraction_status": "confirmed"},
            {"id": doc_pending, "profile_id": p_adult_female, "document_type": "lab_report", "file_name": "pending.pdf", "report_date": "2026-08-01", "extraction_status": "pending_confirmation"},
            {"id": doc_father, "profile_id": p_father, "document_type": "lab_report", "file_name": "father.pdf", "report_date": "2026-08-05", "extraction_status": "confirmed"},
            {"id": doc_other, "profile_id": p_other_user, "document_type": "lab_report", "file_name": "other.pdf", "report_date": "2026-08-05", "extraction_status": "confirmed"},
        ]
    )
    db.tables["health_records"].extend(
        [
            {"id": "r-undated", "document_id": doc_undated, "test_name": "Hb", "value": 12.5, "unit": "g/dL", "verified": True},
            {"id": "r-pending", "document_id": doc_pending, "test_name": "Hb", "value": 12.5, "unit": "g/dL", "verified": False},
            {"id": "r-father", "document_id": doc_father, "test_name": "Hb", "value": 14.5, "unit": "g/dL", "verified": True},
            {"id": "r-other", "document_id": doc_other, "test_name": "Hb", "value": 15.0, "unit": "g/dL", "verified": True},
        ]
    )

    return db, p_adult_female, p_father, doc_ids, doc_undated, doc_pending, doc_father, doc_other


def test_multi_report_comparison_five_reports_trends_units_and_ranges() -> None:
    db, profile_id, p_father, doc_ids, doc_undated, doc_pending, doc_father, doc_other = (
        _setup_multi_report_fixture()
    )
    app.dependency_overrides[get_authenticated_user] = lambda: {"id": USER_A}
    app.dependency_overrides[get_current_user_supabase_client] = lambda: db
    client = TestClient(app)

    try:
        # Month range July..September selects exactly 3 reports chronologically, excluding June/Oct/undated/pending/other-profile
        eligible = client.get(
            f"/api/v1/comparison/reports?from_month=2026-07&to_month=2026-09&profile_id={profile_id}"
        )
        assert eligible.status_code == 200, eligible.text
        ebody = eligible.json()
        assert ebody["count"] == 3
        assert [r["id"] for r in ebody["reports"]] == doc_ids[1:4]
        assert ebody["excluded_missing_date_count"] == 1

        # Compare 2 reports
        res2 = client.post(
            "/api/v1/comparison/multi",
            json={"profile_id": profile_id, "document_ids": [doc_ids[1], doc_ids[0]]},  # intentionally reversed order
        )
        assert res2.status_code == 200, res2.text
        b2 = res2.json()
        assert b2["report_count"] == 2
        assert [r["id"] for r in b2["reports"]] == doc_ids[:2]

        # Compare 3 reports
        res3 = client.post(
            "/api/v1/comparison/multi",
            json={"profile_id": profile_id, "document_ids": doc_ids[1:4]},
        )
        assert res3.status_code == 200
        assert res3.json()["report_count"] == 3

        # Compare all 5 reports
        res5 = client.post(
            "/api/v1/comparison/multi",
            json={"profile_id": profile_id, "document_ids": doc_ids},
        )
        assert res5.status_code == 200, res5.text
        body = res5.json()
        assert body["report_count"] == 5

        by_id = {row["analyte_id"]: row for row in body["parameters"]}

        # 1) Haemoglobin: alias matching, g/L -> g/dL conversion on cell 3, fluctuating trend, Priority 1 & Priority 2 range mixing + range variance flag
        hb = by_id["hemoglobin"]
        assert hb["comparison_unit"] == "g/dL"
        assert hb["unit_conversion_applied"] is True
        assert hb["unit_compatible"] is True
        assert hb["overall_delta"] == 1.8
        assert round(hb["overall_percentage_change"], 2) == 16.07
        assert hb["trend"] == "fluctuating"
        assert hb["reference_range_changed"] is True
        assert hb["cells"][0]["reference_status"] == "below"  # 11.2 < 12.0 printed
        assert hb["cells"][1]["reference_source_type"] == "medically_reviewed_fallback"  # report 2 omitted range -> adult female fallback 12.0-16.0 -> 11.8 below
        assert hb["cells"][1]["reference_status"] == "below"
        assert hb["cells"][2]["raw_value"] == 121.0
        assert hb["cells"][2]["raw_unit"] == "g/L"
        assert hb["cells"][2]["normalized_value"] == 12.1
        assert hb["cells"][2]["converted"] is True
        assert hb["cells"][2]["consecutive_delta"] == 0.3  # 12.1 - 11.8
        assert hb["cells"][4]["reference_status"] == "within"  # 13.0 in 11.5-16.0

        # 2) WBC increasing, Platelet decreasing, MCV stable
        assert by_id["wbc_count"]["trend"] == "increasing"
        assert by_id["platelet_count"]["trend"] == "decreasing"
        assert by_id["mcv"]["trend"] == "stable"
        assert by_id["mcv"]["overall_delta"] == 0.0

        # 3) Missing analyte in middle reports
        rbc = by_id["rbc_count"]
        assert rbc["present_report_count"] == 2
        assert rbc["cells"][1]["present"] is False
        assert rbc["cells"][2]["present"] is False

        # 4) Zero baseline handles safely without ZeroDivisionError
        glu = by_id["glucose_fasting"]
        assert glu["overall_delta"] == 92.0
        assert glu["overall_percentage_change"] is None

        # 5) Incompatible units on Sodium rejected safely
        na = by_id["sodium"]
        assert na["unit_compatible"] is False
        assert na["overall_delta"] is None
        assert na["trend"] == "insufficient_data"

        # 6) Reject cross-profile mixing, unconfirmed/undated docs, and unauthorized accounts
        assert (
            client.post(
                "/api/v1/comparison/multi",
                json={"document_ids": [doc_ids[0], doc_father]},
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/api/v1/comparison/multi",
                json={"profile_id": p_father, "document_ids": [doc_ids[0], doc_ids[1]]},
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/api/v1/comparison/multi",
                json={"document_ids": [doc_ids[0], doc_undated]},
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/api/v1/comparison/multi",
                json={"document_ids": [doc_ids[0], doc_pending]},
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/api/v1/comparison/multi",
                json={"document_ids": [doc_ids[0], doc_other]},
            ).status_code
            == 404
        )
    finally:
        app.dependency_overrides.clear()


def test_configurable_stability_tolerance() -> None:
    from backend.services.report_comparison_service import _classify_longitudinal_trend

    # 10.0 -> 10.1 -> 10.05 (max step 1%)
    pts = [(0, 10.0), (1, 10.1), (2, 10.05)]
    assert _classify_longitudinal_trend(pts, tolerance_percent=0.0) == "fluctuating"
    assert _classify_longitudinal_trend(pts, tolerance_percent=1.5) == "stable"
    assert _classify_longitudinal_trend([(0, 10.0)], tolerance_percent=0.0) == "insufficient_data"


def test_medically_reviewed_reference_range_demographics_pediatrics_and_who_distinction() -> None:
    # 1) Report-printed interval always overrides fallback
    printed = resolve_reference_range(
        analyte_id="hemoglobin",
        measured_value=13.2,
        measured_unit="g/dL",
        report_reference_min=12.5,
        report_reference_max=16.5,
        report_date="2026-10-01",
        patient_dob=None,
        patient_sex_category=None,
    )
    assert printed.source_type == "laboratory_report"
    assert printed.status == "within"

    # 2) Missing patient age prevents guessing fallback (never assume adult for child)
    no_age = resolve_reference_range(
        analyte_id="hemoglobin",
        measured_value=11.5,
        measured_unit="g/dL",
        report_date="2026-10-01",
        patient_dob=None,
        patient_sex_category="female",
    )
    assert no_age.source_type == "unavailable"
    assert no_age.status == "unavailable"
    assert no_age.requires_age is True

    # 3) Missing sex category prevents assuming male or female fallback for sex-stratified Hb
    no_sex = resolve_reference_range(
        analyte_id="hemoglobin",
        measured_value=13.0,
        measured_unit="g/dL",
        report_date="2026-10-01",
        patient_dob="1990-01-01",
        patient_sex_category=None,
    )
    assert no_sex.source_type == "unavailable"
    assert no_sex.requires_sex is True

    # 4) Pediatric range matched accurately (4-year-old child: 11.0-14.0 g/dL, 11.4 is within pediatric range!)
    pediatric = resolve_reference_range(
        analyte_id="hemoglobin",
        measured_value=11.4,
        measured_unit="g/dL",
        report_date="2026-10-01",
        patient_dob="2022-05-01",
        patient_sex_category="male",
    )
    assert pediatric.source_type == "medically_reviewed_fallback"
    assert pediatric.reference_min == 11.0
    assert pediatric.reference_max == 14.0
    assert pediatric.status == "within"

    # 5) Unit conversion on fallback range (measured in g/L vs g/dL adult male 13.5-17.5 -> 135-175 g/L)
    unit_conv = resolve_reference_range(
        analyte_id="hemoglobin",
        measured_value=180.0,
        measured_unit="g/L",
        report_date="2026-10-01",
        patient_dob=date(1985, 3, 10),
        patient_sex_category="male",
    )
    assert unit_conv.source_type == "medically_reviewed_fallback"
    assert unit_conv.reference_min == 135.0
    assert unit_conv.reference_max == 175.0
    assert unit_conv.unit == "g/L"
    assert unit_conv.status == "above"

    # 6) Explicit WHO cutoff distinction in policy note
    assert "WHO" in DATASET_POLICY_NOTE
    assert "distinct" in DATASET_POLICY_NOTE.lower()
