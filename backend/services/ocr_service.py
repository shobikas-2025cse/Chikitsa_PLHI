"""Page-level OCR for PDF pages that PyMuPDF could not read as text."""

from functools import lru_cache
import os
from threading import Lock
from typing import Any

import numpy as np
import pymupdf

from backend.schemas.documents import ExtractedPage, PdfExtractionData
from backend.services.ocr_worker import (
    OCR_CPU_THREADS,
    OCR_DETECTION_MODEL,
    OCR_REC_BATCH_SIZE,
    OCR_RECOGNITION_MODEL,
    _STARTUP_ENV_DEFAULTS,
    extract_recognized_text,
    resize_for_ocr,
    run_isolated_ocr,
)

OCR_RENDER_DPI = 150
_engine_lock = Lock()


@lru_cache(maxsize=1)
def _get_ocr_engine() -> Any:
    """Load PaddleOCR only when an in-process OCR engine is requested."""
    for key, value in _STARTUP_ENV_DEFAULTS.items():
        os.environ.setdefault(key, value)
    from paddleocr import PaddleOCR

    return PaddleOCR(
        text_detection_model_name=OCR_DETECTION_MODEL,
        text_recognition_model_name=OCR_RECOGNITION_MODEL,
        text_recognition_batch_size=OCR_REC_BATCH_SIZE,
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
        engine="paddle",
        enable_mkldnn=False,
        cpu_threads=OCR_CPU_THREADS,
    )


_DEFAULT_GET_OCR_ENGINE = _get_ocr_engine


def _recognized_text(results: Any) -> str:
    return extract_recognized_text(results)


def _render_page_rgb(page: pymupdf.Page, *, dpi: int = OCR_RENDER_DPI) -> np.ndarray:
    pixmap = page.get_pixmap(dpi=dpi, alpha=False)
    image = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(
        pixmap.height, pixmap.width, pixmap.n
    )
    if pixmap.n == 4:
        image = image[:, :, :3]
    return np.ascontiguousarray(image)


def render_pdf_pages_rgb(
    pdf_bytes: bytes,
    page_numbers: list[int] | None = None,
    *,
    dpi: int = 200,
    max_pages: int = 4,
) -> list[tuple[int, np.ndarray]]:
    """Render selected 1-based PDF pages to contiguous RGB arrays for recovery passes."""
    rendered: list[tuple[int, np.ndarray]] = []
    try:
        pdf = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    except Exception:
        return rendered
    try:
        target_pages = page_numbers or list(range(1, pdf.page_count + 1))
        for page_number in target_pages[:max_pages]:
            if 1 <= page_number <= pdf.page_count:
                rendered.append(
                    (page_number, _render_page_rgb(pdf.load_page(page_number - 1), dpi=dpi))
                )
    finally:
        pdf.close()
    return rendered


def _run_page_ocr(
    engine: Any,
    page: pymupdf.Page,
    *,
    dpi: int = OCR_RENDER_DPI,
    high_detail: bool = False,
) -> str:
    image = _render_page_rgb(page, dpi=dpi)
    if engine is None:
        return run_isolated_ocr(image, high_detail=True) if high_detail else run_isolated_ocr(image)
    return _recognized_text(engine.predict(resize_for_ocr(image)))


def extract_ocr_text(
    pdf_bytes: bytes,
    extraction_data: PdfExtractionData,
    *,
    engine: Any | None = None,
) -> PdfExtractionData:
    """OCR only flagged pages and return page text/status merged into extraction_data.

    OCR errors are isolated to the affected page. Public error strings are not
    included in the result because provider/runtime exceptions may contain data.
    """
    required_pages = {page.page_number for page in extraction_data.pages if page.ocr_required}
    if not required_pages:
        return extraction_data

    mutable_pages = {page.page_number: page for page in extraction_data.pages}
    try:
        pdf = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    except Exception:
        return extraction_data.model_copy(
            update={
                "extraction_status": "ocr_required",
                "pages": [
                    page.model_copy(update={"ocr_status": "failed"})
                    if page.page_number in required_pages
                    else page
                    for page in extraction_data.pages
                ],
            }
        )

    try:
        active_engine = engine
        use_isolated_worker = False
        if active_engine is None:
            if _get_ocr_engine is _DEFAULT_GET_OCR_ENGINE:
                use_isolated_worker = True
            else:
                try:
                    with _engine_lock:
                        active_engine = _get_ocr_engine()
                except Exception:
                    active_engine = None

        for page_number in sorted(required_pages):
            page_result = mutable_pages[page_number]
            if not use_isolated_worker and active_engine is None:
                mutable_pages[page_number] = page_result.model_copy(
                    update={"ocr_status": "failed"}
                )
                continue
            try:
                rendered_page = pdf.load_page(page_number - 1)
                ocr_text = _run_page_ocr(
                    None if use_isolated_worker else active_engine,
                    rendered_page,
                )
                merged_text = "\n".join(
                    part for part in (page_result.text.strip(), ocr_text.strip()) if part
                )
                mutable_pages[page_number] = page_result.model_copy(
                    update={"text": merged_text, "ocr_status": "completed"}
                )
            except Exception:
                mutable_pages[page_number] = page_result.model_copy(
                    update={"ocr_status": "failed"}
                )
    finally:
        pdf.close()

    pages = [mutable_pages[page.page_number] for page in extraction_data.pages]
    failed = any(page.ocr_status == "failed" for page in pages)
    return extraction_data.model_copy(
        update={"extraction_status": "ocr_required" if failed else "completed", "pages": pages}
    )
