
from __future__ import annotations

import io

import pytest
import pymupdf

from backend.services.document_persistence_service import validate_document
from backend.services.pdf_extractor import extract_text_from_pdf


@pytest.mark.parametrize(
    ("filename", "mime", "content"),
    [
        ("report.jpg", "image/jpeg", b"\xff\xd8\xff"),
        ("report.jpeg", "image/jpeg", b"\xff\xd8\xff"),
        ("report.png", "image/png", b"\x89PNG\r\n\x1a\n"),
        ("report.webp", "image/webp", b"RIFFxxxxWEBP"),
    ],
)
def test_image_documents_are_rejected(filename, mime, content):
    with pytest.raises(ValueError, match="Only PDF files are supported"):
        validate_document(content, mime, filename)


def test_image_uploads_are_rejected_by_extraction_endpoint(authenticated_client):
    response = authenticated_client.post(
        "/api/v1/documents/extract-structured",
        data={"document_type": "lab_report"},
        files={"file": ("report.png", b"\x89PNG\r\n\x1a\n", "image/png")},
    )

    assert response.status_code == 400
    assert "Only PDF files are supported" in response.text


def test_pdf_validation_and_extraction_contract_remains_supported():
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), "Digital blood test report with glucose 90 mg/dL")
    pdf_bytes = document.tobytes()

    assert validate_document(
        pdf_bytes, "application/pdf", "report.pdf"
    ) == ("application/pdf", ".pdf")

    result = extract_text_from_pdf(pdf_bytes)
    assert "glucose 90 mg/dL" in result.pages[0].text
