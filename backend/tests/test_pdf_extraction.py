import pymupdf
import pytest

from backend.services.pdf_extractor import (
    MAX_PDF_UPLOAD_BYTES,
    PdfPayloadTooLargeError,
    PdfValidationError,
    extract_text_from_pdf,
)


def _build_pdf_bytes(page_texts: list[str], encrypt_password: str | None = None) -> bytes:
    """Create an in-memory PDF document with the given page texts."""
    doc = pymupdf.open()
    for text in page_texts:
        page = doc.new_page()
        if text:
            page.insert_text((72, 72), text)
    if encrypt_password:
        return doc.tobytes(
            encryption=pymupdf.PDF_ENCRYPT_AES_256,
            user_pw=encrypt_password,
            owner_pw=encrypt_password,
        )
    return doc.tobytes()


def _build_mixed_text_and_image_pdf(text_page_content: str) -> bytes:
    """Create a 2-page PDF: page 1 has selectable text, page 2 is image-only."""
    doc = pymupdf.open()

    text_page = doc.new_page()
    text_page.insert_text((72, 72), text_page_content)

    image_page = doc.new_page()
    pixmap = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 120, 120), False)
    pixmap.set_rect(pixmap.irect, (200, 200, 200))
    image_page.insert_image(image_page.rect, pixmap=pixmap)

    return doc.tobytes()


def _mock_ocr_completed(_pdf_bytes, extraction_data):
    pages = [
        page.model_copy(update={
            "ocr_status": "completed" if page.ocr_required else "not_required",
        })
        for page in extraction_data.pages
    ]
    return extraction_data.model_copy(
        update={"extraction_status": "completed", "pages": pages}
    )


# --- Unit tests for extract_text_from_pdf ---


def test_extract_multipage_pdf_preserves_page_numbers_and_text() -> None:
    pdf_bytes = _build_pdf_bytes(
        [
            "Patient Name: Jane Doe\nHemoglobin: 13.8 g/dL",
            "Page 2 Summary\nCholesterol Total: 185 mg/dL",
        ]
    )

    result = extract_text_from_pdf(pdf_bytes, filename="lab_report.pdf")

    assert result.filename == "lab_report.pdf"
    assert result.total_pages == 2
    assert result.extraction_status == "completed"
    assert result.ocr_required is False
    assert [p.page_number for p in result.pages] == [1, 2]
    assert [p.ocr_required for p in result.pages] == [False, False]
    assert "Hemoglobin: 13.8 g/dL" in result.pages[0].text
    assert "Cholesterol Total: 185 mg/dL" in result.pages[1].text


def test_extract_blank_or_image_only_pdf_marks_ocr_required() -> None:
    pdf_bytes = _build_pdf_bytes(["", ""])

    result = extract_text_from_pdf(pdf_bytes, filename="scanned_report.pdf")

    assert result.total_pages == 2
    assert result.extraction_status == "ocr_required"
    assert result.ocr_required is True
    assert len(result.pages) == 2
    assert result.pages[0].page_number == 1
    assert result.pages[0].text == ""
    assert result.pages[0].ocr_required is True
    assert result.pages[1].page_number == 2
    assert result.pages[1].text == ""
    assert result.pages[1].ocr_required is True


def test_extract_low_text_pdf_marks_ocr_required() -> None:
    pdf_bytes = _build_pdf_bytes(["1", "2", "3"])

    result = extract_text_from_pdf(pdf_bytes, filename="watermark_only.pdf")

    assert result.total_pages == 3
    assert result.extraction_status == "ocr_required"
    assert result.ocr_required is True
    assert all(page.ocr_required is True for page in result.pages)


def test_extract_mixed_text_and_image_pdf_flags_only_scanned_page() -> None:
    pdf_bytes = _build_mixed_text_and_image_pdf(
        "Patient Name: Jane Doe\nHemoglobin: 13.8 g/dL\nWBC: 6200 /uL"
    )

    result = extract_text_from_pdf(pdf_bytes, filename="mixed_report.pdf")

    assert result.total_pages == 2
    assert result.extraction_status == "ocr_required"
    assert result.ocr_required is True

    assert result.pages[0].page_number == 1
    assert result.pages[0].ocr_required is False
    assert "Hemoglobin: 13.8 g/dL" in result.pages[0].text

    assert result.pages[1].page_number == 2
    assert result.pages[1].ocr_required is True
    assert result.pages[1].text == ""


def test_extract_empty_bytes_raises_validation_error() -> None:
    with pytest.raises(PdfValidationError, match="empty"):
        extract_text_from_pdf(b"", filename="empty.pdf")


def test_extract_non_pdf_bytes_raises_validation_error() -> None:
    with pytest.raises(PdfValidationError, match="not a valid PDF"):
        extract_text_from_pdf(b"Plain text content, not a PDF", filename="fake.pdf")


def test_extract_corrupted_pdf_raises_validation_error() -> None:
    with pytest.raises(PdfValidationError, match="Invalid or corrupted"):
        extract_text_from_pdf(b"%PDF-1.4\n%%corrupted-binary-garbage", filename="broken.pdf")


def test_extract_encrypted_pdf_raises_validation_error() -> None:
    encrypted_bytes = _build_pdf_bytes(
        ["Confidential medical record details for testing."],
        encrypt_password="secret",
    )

    with pytest.raises(PdfValidationError, match="Password-protected"):
        extract_text_from_pdf(encrypted_bytes, filename="locked.pdf")


def test_extract_oversized_pdf_raises_payload_too_large() -> None:
    oversized = b"%PDF-1.4\n" + (b"0" * MAX_PDF_UPLOAD_BYTES)

    with pytest.raises(PdfPayloadTooLargeError, match="10 MB"):
        extract_text_from_pdf(oversized, filename="huge.pdf")


# --- API route tests ---


def test_health_endpoint_preserved(client) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_extract_text_requires_authentication(client) -> None:
    pdf_bytes = _build_pdf_bytes(["Patient Name: Jane Doe\nGlucose: 95 mg/dL"])
    response = client.post(
        "/api/v1/documents/extract-text",
        files={"file": ("sample.pdf", pdf_bytes, "application/pdf")},
    )
    assert response.status_code == 401


def test_extract_text_endpoint_success(authenticated_client) -> None:
    pdf_bytes = _build_pdf_bytes(
        [
            "Chikitsa Lab Report\nHemoglobin A1c: 5.6%",
            "Follow-up Notes\nContinue balanced diet.",
        ]
    )

    response = authenticated_client.post(
        "/api/v1/documents/extract-text",
        files={"file": ("sample_report.pdf", pdf_bytes, "application/pdf")},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["message"] == "PDF text extracted successfully"
    assert payload["data"]["filename"] == "sample_report.pdf"
    assert payload["data"]["total_pages"] == 2
    assert payload["data"]["extraction_status"] == "completed"
    assert payload["data"]["ocr_required"] is False
    assert len(payload["data"]["pages"]) == 2
    assert payload["data"]["pages"][0]["page_number"] == 1
    assert payload["data"]["pages"][0]["ocr_required"] is False
    assert payload["data"]["pages"][0]["ocr_status"] == "not_required"
    assert "Hemoglobin A1c: 5.6%" in payload["data"]["pages"][0]["text"]
    assert payload["data"]["pages"][1]["page_number"] == 2
    assert payload["data"]["pages"][1]["ocr_required"] is False
    assert "Continue balanced diet." in payload["data"]["pages"][1]["text"]


def test_extract_text_endpoint_ocr_required(authenticated_client, monkeypatch) -> None:
    monkeypatch.setattr(
        "backend.routes.documents.extract_ocr_text", _mock_ocr_completed
    )
    pdf_bytes = _build_pdf_bytes([""])

    response = authenticated_client.post(
        "/api/v1/documents/extract-text",
        files={"file": ("scanned.pdf", pdf_bytes, "application/pdf")},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["data"]["total_pages"] == 1
    assert payload["data"]["extraction_status"] == "completed"
    assert payload["data"]["ocr_required"] is True
    assert payload["data"]["pages"] == [
        {
            "page_number": 1,
            "text": "",
            "ocr_required": True,
            "ocr_status": "completed",
        }
    ]


def test_extract_text_endpoint_mixed_pdf(authenticated_client, monkeypatch) -> None:
    monkeypatch.setattr(
        "backend.routes.documents.extract_ocr_text", _mock_ocr_completed
    )
    pdf_bytes = _build_mixed_text_and_image_pdf(
        "Chikitsa Lab Report\nFasting Glucose: 94 mg/dL"
    )

    response = authenticated_client.post(
        "/api/v1/documents/extract-text",
        files={"file": ("mixed.pdf", pdf_bytes, "application/pdf")},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["data"]["total_pages"] == 2
    assert payload["data"]["extraction_status"] == "completed"
    assert payload["data"]["ocr_required"] is True
    assert payload["data"]["pages"][0]["page_number"] == 1
    assert payload["data"]["pages"][0]["ocr_required"] is False
    assert payload["data"]["pages"][0]["ocr_status"] == "not_required"
    assert "Fasting Glucose: 94 mg/dL" in payload["data"]["pages"][0]["text"]
    assert payload["data"]["pages"][1] == {
        "page_number": 2,
        "text": "",
        "ocr_required": True,
        "ocr_status": "completed",
    }


def test_extract_text_endpoint_rejects_non_pdf_extension(authenticated_client) -> None:
    response = authenticated_client.post(
        "/api/v1/documents/extract-text",
        files={"file": ("notes.txt", b"hello world", "text/plain")},
    )

    assert response.status_code == 400
    assert "Only PDF files" in response.json()["detail"]


def test_extract_text_endpoint_rejects_invalid_content_type(authenticated_client) -> None:
    pdf_bytes = _build_pdf_bytes(["Some valid PDF text content here."])
    response = authenticated_client.post(
        "/api/v1/documents/extract-text",
        files={"file": ("report.pdf", pdf_bytes, "image/png")},
    )

    assert response.status_code == 400
    assert "Invalid file content type" in response.json()["detail"]


def test_extract_text_endpoint_rejects_empty_file(authenticated_client) -> None:
    response = authenticated_client.post(
        "/api/v1/documents/extract-text",
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )

    assert response.status_code == 400
    assert "empty" in response.json()["detail"].lower()


def test_extract_text_endpoint_rejects_corrupted_pdf(authenticated_client) -> None:
    response = authenticated_client.post(
        "/api/v1/documents/extract-text",
        files={"file": ("corrupt.pdf", b"%PDF-1.7\nbad-data", "application/pdf")},
    )

    assert response.status_code == 400


def test_extract_text_endpoint_rejects_oversized_upload(authenticated_client) -> None:
    oversized = b"%PDF-1.4\n" + (b"x" * MAX_PDF_UPLOAD_BYTES)
    response = authenticated_client.post(
        "/api/v1/documents/extract-text",
        files={"file": ("oversized.pdf", oversized, "application/pdf")},
    )

    assert response.status_code == 413
    assert "10 MB" in response.json()["detail"]
