from types import SimpleNamespace
from typing import Any

import pymupdf

from backend.services.ocr_service import extract_ocr_text
from backend.services.pdf_extractor import extract_text_from_pdf


def _build_pdf(page_texts: list[str]) -> bytes:
    document = pymupdf.open()
    for text in page_texts:
        page = document.new_page()
        if text:
            page.insert_text((72, 72), text)
    return document.tobytes()


class _FakeOcr:
    def __init__(self, outputs: list[str | Exception]) -> None:
        self.outputs = outputs
        self.inputs: list[Any] = []

    def predict(self, image: Any) -> list[SimpleNamespace]:
        self.inputs.append(image)
        output = self.outputs[len(self.inputs) - 1]
        if isinstance(output, Exception):
            raise output
        return [SimpleNamespace(json={"res": {"rec_texts": output.splitlines()}})]


def test_digital_pdf_does_not_initialize_or_call_ocr() -> None:
    pdf_bytes = _build_pdf(["A sufficiently long digital medical report text."])
    extraction = extract_text_from_pdf(pdf_bytes)
    engine = _FakeOcr([])

    result = extract_ocr_text(pdf_bytes, extraction, engine=engine)

    assert result.pages[0].text == extraction.pages[0].text
    assert result.pages[0].ocr_status == "not_required"
    assert engine.inputs == []


def test_scanned_pdf_is_rendered_and_ocr_text_is_returned_with_page_number() -> None:
    pdf_bytes = _build_pdf([""])
    extraction = extract_text_from_pdf(pdf_bytes)
    engine = _FakeOcr(["Prescription\nMetformin 500 mg"])

    result = extract_ocr_text(pdf_bytes, extraction, engine=engine)

    assert result.pages[0].page_number == 1
    assert result.pages[0].text == "Prescription\nMetformin 500 mg"
    assert result.pages[0].ocr_required is True
    assert result.pages[0].ocr_status == "completed"
    assert result.extraction_status == "completed"
    assert len(engine.inputs) == 1


def test_mixed_pdf_ocr_runs_only_for_flagged_page_and_preserves_digital_text() -> None:
    digital_text = "Digital report text with sufficient characters to pass detection."
    pdf_bytes = _build_pdf([digital_text, ""])
    extraction = extract_text_from_pdf(pdf_bytes)
    engine = _FakeOcr(["Scanned page lab result: glucose 95 mg/dL"])

    result = extract_ocr_text(pdf_bytes, extraction, engine=engine)

    assert result.pages[0].text == digital_text
    assert result.pages[0].ocr_status == "not_required"
    assert "glucose 95 mg/dL" in result.pages[1].text
    assert result.pages[1].page_number == 2
    assert result.pages[1].ocr_status == "completed"
    assert len(engine.inputs) == 1


def test_ocr_failure_isolated_to_page_and_retains_existing_text() -> None:
    pdf_bytes = _build_pdf(["", ""])
    extraction = extract_text_from_pdf(pdf_bytes)
    engine = _FakeOcr([RuntimeError("private runtime detail"), "Readable second page"])

    result = extract_ocr_text(pdf_bytes, extraction, engine=engine)

    assert result.pages[0].ocr_status == "failed"
    assert result.pages[0].text == ""
    assert result.pages[1].ocr_status == "completed"
    assert result.pages[1].text == "Readable second page"
    assert result.extraction_status == "ocr_required"
    assert "private runtime detail" not in str(result.model_dump())


def test_paddle_engine_initialization_failure_marks_only_required_pages_failed(monkeypatch) -> None:
    from backend.services import ocr_service

    pdf_bytes = _build_pdf(["", "Digital report has enough characters for extraction."])
    extraction = extract_text_from_pdf(pdf_bytes)
    monkeypatch.setattr(ocr_service, "_get_ocr_engine", lambda: (_ for _ in ()).throw(ImportError()))

    result = extract_ocr_text(pdf_bytes, extraction)

    assert result.pages[0].ocr_status == "failed"
    assert result.pages[1].ocr_status == "not_required"
