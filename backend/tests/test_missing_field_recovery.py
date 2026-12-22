from __future__ import annotations

import io
import json
from types import SimpleNamespace

import numpy as np
import pymupdf
from PIL import Image

from backend.config import Settings
from backend.schemas.documents import (
    ExtractedMedicalFields,
    ExtractedPage,
    LabTestResult,
    PdfExtractionData,
    PrescriptionMedication,
    StructuredExtractionData,
)
from backend.services.ai_extraction_service import extract_structured_medical_data
from backend.services.lab_normalization import normalize_lab_result_fields
from backend.services.missing_field_recovery import (
    identify_missing_fields,
    recover_missing_fields,
)
from backend.services.ocr_worker import extract_recognized_text
from backend.services.pdf_extractor import extract_text_from_pdf


def _settings() -> Settings:
    return Settings(
        supabase_url="https://test-project.supabase.co",
        supabase_anon_key="test-anon-key",
        gemini_api_key="real-looking-test-key",
        cors_allowed_origins="http://localhost:5173",
    )


def _jpeg_bytes(size: tuple[int, int] = (120, 80)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, (255, 255, 255)).save(buf, format="JPEG")
    return buf.getvalue()


def _png_bytes(size: tuple[int, int] = (120, 80)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, (255, 255, 255)).save(buf, format="PNG")
    return buf.getvalue()


def test_spatial_ocr_line_grouping_aligns_table_columns() -> None:
    # Out-of-order boxes on two rows: Row 1 (y=10..30), Row 2 (y=50..70)
    fake_result = SimpleNamespace(
        json={
            "res": {
                "rec_texts": ["12.5 - 16.3", "HAEMOGLOBIN", "0.5", "13.6", "gm/dl", "BASOPHIL"],
                "rec_boxes": [
                    [300, 10, 420, 28],   # row 1 col 3
                    [20, 12, 140, 29],    # row 1 col 1
                    [180, 52, 220, 68],   # row 2 col 2
                    [180, 11, 225, 28],   # row 1 col 2
                    [240, 11, 290, 28],   # row 1 col 3 unit
                    [20, 50, 130, 69],    # row 2 col 1
                ],
            }
        }
    )
    ordered_text = extract_recognized_text([fake_result])
    lines = ordered_text.splitlines()
    assert lines[0] == "HAEMOGLOBIN  13.6  gm/dl  12.5 - 16.3"
    assert lines[1] == "BASOPHIL  0.5"


def test_pdf_with_sparse_header_and_embedded_image_flags_ocr_required() -> None:
    doc = pymupdf.open()
    page = doc.new_page()
    # Short digital header (~45 chars) + embedded scanned lab table image
    page.insert_text((72, 72), "Bioline Laboratory - Patient: SURYA K")
    pixmap = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 160, 120), False)
    pixmap.set_rect(pixmap.irect, (240, 240, 240))
    page.insert_image(pymupdf.Rect(72, 120, 300, 320), pixmap=pixmap)

    extracted = extract_text_from_pdf(doc.tobytes(), filename="mixed_table.pdf")
    assert extracted.ocr_required is True
    assert extracted.pages[0].ocr_required is True


def test_automatic_missing_field_recovery_recovers_null_lab_values_and_metadata_from_image() -> None:
    initial = StructuredExtractionData(
        filename="royal_care.jpg",
        document_type="lab_report",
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
                    parameter="HAEMOGLOBIN",
                    result_value="13.6",
                    unit="gm/dl",
                    reference_range="12.5 - 16.3",
                    evidence_text="HAEMOGLOBIN 13.6 gm/dl",
                    needs_review=False,
                ),
                LabTestResult(
                    test_name="CBC",
                    parameter="BASOPHIL",
                    result_value=None,  # Missed on first OCR pass
                    unit=None,
                    reference_range=None,
                    evidence_text=None,
                    needs_review=True,
                    review_reason="Result value not found",
                ),
            ]
        ),
        patient_name=None,
        provider_name=None,
        report_category=None,
        report_date=None,
        display_name="royal_care.jpg",
        warnings=[],
    )
    gaps = identify_missing_fields(initial)
    assert gaps["has_recoverable_gaps"] is True
    assert gaps["incomplete_lab_indices"] == [1]

    pdf_data = PdfExtractionData(
        filename="royal_care.jpg",
        total_pages=1,
        extraction_status="completed",
        ocr_required=True,
        pages=[ExtractedPage(page_number=1, text="HAEMOGLOBIN 13.6 gm/dl", ocr_required=True, ocr_status="completed")],
    )

    recovery_payload = {
        "patient_name": "Mr. SURYA",
        "provider_name": "ROYAL CARE HOSPITALS",
        "report_category": "Complete Blood Count",
        "report_date": "02/12/2026",
        "lab_results": [
            {
                "test_name": "CBC",
                "parameter": "BASOPHIL",
                "result_value": "0.5",
                "unit": "%",
                "reference_range": "0 - 1",
                "flag": None,
                "report_date": "02/12/2026",
                "evidence_text": "BASOPHIL 0.5 % 0 - 1",
                "needs_review": False,
                "review_reason": None,
            }
        ],
    }
    captured_contents = []
    fake_client = SimpleNamespace(
        models=SimpleNamespace(
            generate_content=lambda **kwargs: (
                captured_contents.append(kwargs["contents"]),
                SimpleNamespace(text=json.dumps(recovery_payload)),
            )[1]
        )
    )

    recovered = recover_missing_fields(
        extraction=initial,
        pdf_data=pdf_data,
        document_bytes=_jpeg_bytes(),
        file_extension=".jpg",
        profile_name="Sethukamal",
        settings=_settings(),
        client=fake_client,
        ocr_runner=lambda _arr: "Patient Name: Mr. SURYA\nROYAL CARE HOSPITALS\nBASOPHIL  0.5  %  0 - 1",
    )

    assert len(captured_contents) == 1
    assert recovered.patient_name == "Mr. SURYA"
    assert recovered.provider_name == "ROYAL CARE HOSPITALS"
    assert recovered.report_category == "Complete Blood Count"
    assert recovered.report_date == "2026-12-02"
    assert recovered.display_name == "Mr. SURYA – ROYAL CARE HOSPITALS – Complete Blood Count"

    baso = recovered.extracted_fields.lab_results[1]
    assert baso.result_value == "0.5"
    assert baso.unit == "%"
    assert baso.reference_range == "0 - 1"
    assert baso.reference_min == 0.0
    assert baso.reference_max == 1.0
    assert baso.evidence_text == "BASOPHIL 0.5 % 0 - 1"


def test_recovery_never_fabricates_unreadable_values_or_converts_null_to_zero() -> None:
    initial = StructuredExtractionData(
        filename="handwritten_rx.png",
        document_type="prescription",
        extraction_status="needs_review",
        verification_status="pending_user_confirmation",
        total_pages=1,
        ocr_required=True,
        ocr_required_pages=[1],
        ocr_failed_pages=[],
        extracted_fields=ExtractedMedicalFields(
            medications=[
                PrescriptionMedication(
                    medicine_name="T. MICROFLAM P",
                    dosage=None,
                    frequency=None,
                    duration=None,
                    evidence_text="T. MICROFLAM P",
                    needs_review=True,
                    review_reason="Handwritten dosage unclear",
                )
            ]
        ),
        patient_name=None,
        provider_name="KONGUNAD HOSPITALS PVT LTD",
        report_category="PRESCRIPTION FORM",
        display_name="Sethukamal – KONGUNAD HOSPITALS PVT LTD – Prescription",
        warnings=[],
    )
    pdf_data = PdfExtractionData(
        filename="handwritten_rx.png",
        total_pages=1,
        extraction_status="completed",
        ocr_required=True,
        pages=[ExtractedPage(page_number=1, text="KONGUNAD HOSPITALS PVT LTD PRESCRIPTION FORM", ocr_required=True, ocr_status="completed")],
    )
    # Gemini cannot read the handwritten dose -> keeps null safely
    fake_client = SimpleNamespace(
        models=SimpleNamespace(
            generate_content=lambda **_kwargs: SimpleNamespace(
                text=json.dumps(
                    {
                        "patient_name": None,
                        "provider_name": "KONGUNAD HOSPITALS PVT LTD",
                        "report_category": "PRESCRIPTION FORM",
                        "report_date": "18/03/2023",
                        "medications": [
                            {
                                "medicine_name": "T. MICROFLAM P",
                                "dosage": None,
                                "frequency": None,
                                "duration": None,
                                "instructions": None,
                                "evidence_text": "T. MICROFLAM P",
                                "needs_review": True,
                                "review_reason": "Handwritten dose illegible",
                            }
                        ],
                    }
                )
            )
        )
    )

    recovered = recover_missing_fields(
        extraction=initial,
        pdf_data=pdf_data,
        document_bytes=_png_bytes(),
        file_extension=".png",
        profile_name="Sethukamal",
        settings=_settings(),
        client=fake_client,
        ocr_runner=lambda _arr: "T. MICROFLAM P",
    )
    med = recovered.extracted_fields.medications[0]
    assert med.dosage is None
    assert med.needs_review is True
    assert recovered.patient_name is None
    assert recovered.report_date == "2023-03-18"
    assert recovered.display_name == "Sethukamal – KONGUNAD HOSPITALS PVT LTD – Prescription"


def test_multisection_report_naming_and_textual_urine_findings() -> None:
    payload = {
        "patient_name": "Mr. SURYA K",
        "provider_name": "Bioline Laboratory",
        "report_category": None,
        "report_date": "27/11/2026",
        "lab_results": [
            {
                "test_name": "Complete blood count",
                "parameter": "Haemoglobin",
                "result_value": "13.4",
                "unit": "g/dL",
                "reference_range": "13.0 - 17.0",
                "report_date": "27/11/2026",
                "evidence_text": "Haemoglobin 13.4 g/dL",
                "needs_review": False,
            },
            {
                "test_name": "Urine complete analysis",
                "parameter": "UROBILINOGEN",
                "result_value": "Within Normal Limits",
                "unit": None,
                "reference_range": "Within normal limits",
                "report_date": "27/11/2026",
                "evidence_text": "UROBILINOGEN Within Normal Limits",
                "needs_review": False,
            },
            {
                "test_name": "Urine complete analysis",
                "parameter": "LEUCOCYTES",
                "result_value": "2 - 4",
                "unit": "/hpf",
                "reference_range": "3 - 5",
                "report_date": "27/11/2026",
                "evidence_text": "LEUCOCYTES 2 - 4 /hpf",
                "needs_review": False,
            },
            {
                "test_name": "Urine complete analysis",
                "parameter": "OTHERS",
                "result_value": "-",
                "unit": None,
                "reference_range": "None",
                "report_date": "27/11/2026",
                "evidence_text": "OTHERS -",
                "needs_review": False,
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
        filename="049394.pdf",
        total_pages=4,
        extraction_status="completed",
        ocr_required=False,
        pages=[ExtractedPage(page_number=1, text="Bioline Laboratory CBC and Urine", ocr_required=False)],
    )
    result = extract_structured_medical_data(
        pdf_data, "lab_report", settings=_settings(), client=fake_client
    )
    assert result.report_category == "Complete blood count & Urine complete analysis"
    assert (
        result.display_name
        == "Mr. SURYA K – Bioline Laboratory – Complete blood count & Urine complete analysis"
    )
    assert result.report_date == "2026-11-27"
    assert result.extracted_fields.lab_results[1].flag == "Within Normal Limits"
    assert result.extracted_fields.lab_results[2].flag == "2 - 4"
    assert result.extracted_fields.lab_results[3].result_value is None

    # Single textual/hyphen normalization check preserves numeric 0 vs absent '-'
    baso_zero = normalize_lab_result_fields({"parameter": "Basophils", "result_value": "00", "unit": "%"})
    assert baso_zero["result_value"] == "00"


def test_prepare_visual_pages_skips_digital_pdf_and_recovery_skips_redundant_ocr() -> None:
    from backend.services.missing_field_recovery import (
        _second_pass_ocr_and_visuals,
        prepare_visual_page_bytes,
    )

    digital_pdf = PdfExtractionData(
        filename="digital.pdf",
        total_pages=1,
        extraction_status="completed",
        ocr_required=False,
        pages=[ExtractedPage(page_number=1, text="X" * 200, ocr_required=False, ocr_status="not_required")],
    )
    assert (
        prepare_visual_page_bytes(
            pdf_data=digital_pdf,
            document_bytes=b"%PDF-1.4",
            file_extension=".pdf",
        )
        == []
    )

    rich_image_pdf = PdfExtractionData(
        filename="scan.jpg",
        total_pages=1,
        extraction_status="completed",
        ocr_required=True,
        pages=[
            ExtractedPage(
                page_number=1,
                text="TOTAL WBC COUNT 4800 cells/cumm " + ("HAEMOGLOBIN 13.6 gm/dl " * 8),
                ocr_required=True,
                ocr_status="completed",
            )
        ],
    )
    visuals = prepare_visual_page_bytes(
        pdf_data=rich_image_pdf,
        document_bytes=_jpeg_bytes(),
        file_extension=".jpg",
    )
    assert len(visuals) == 1
    assert visuals[0].startswith(b"\xff\xd8")

    # When no explicit ocr_runner is injected and page already has >= 120 chars,
    # second pass returns visuals without spawning another slow CPU OCR run.
    recovered_text, rec_visuals = _second_pass_ocr_and_visuals(
        pdf_data=rich_image_pdf,
        document_bytes=_jpeg_bytes(),
        file_extension=".jpg",
        gaps={
            "missing_metadata": ["report_category"],
            "incomplete_lab_indices": [],
            "incomplete_med_indices": [],
            "empty_extraction": False,
        },
        ocr_runner=None,
    )
    assert recovered_text == ""
    assert len(rec_visuals) == 1
