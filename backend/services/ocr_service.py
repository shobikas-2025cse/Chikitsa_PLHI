"""Page-level OCR for PDF pages that PyMuPDF could not read as text."""

from functools import lru_cache
from threading import Lock
from typing import Any

import numpy as np
import pymupdf

from backend.schemas.documents import ExtractedPage, PdfExtractionData

OCR_RENDER_DPI = 200
_engine_lock = Lock()


@lru_cache(maxsize=1)
def _get_ocr_engine() -> Any:
    """Load PaddleOCR only when an OCR-required page is encountered."""
    from paddleocr import PaddleOCR

    return PaddleOCR(
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
        engine="paddle",
        enable_mkldnn=False,
    )


def _get_result_data(result: Any) -> dict[str, Any]:
    value = getattr(result, "json", None)
    if callable(value):
        value = value()
    if isinstance(value, dict):
        nested = value.get("res")
        return nested if isinstance(nested, dict) else value
    if isinstance(result, dict):
        nested = result.get("res")
        return nested if isinstance(nested, dict) else result
    return {}


def _recognized_text(results: Any) -> str:
    if results is None:
        return ""
    if not isinstance(results, (list, tuple)):
        results = [results]

    lines: list[str] = []
    for result in results:
        data = _get_result_data(result)
        texts = data.get("rec_texts", [])
        if isinstance(texts, (list, tuple)):
            lines.extend(str(text).strip() for text in texts if str(text).strip())
        elif isinstance(texts, str) and texts.strip():
            lines.append(texts.strip())
        elif isinstance(data.get("rec_text"), str) and data["rec_text"].strip():
            lines.append(data["rec_text"].strip())
    return "\n".join(lines)


def _run_page_ocr(engine: Any, page: pymupdf.Page) -> str:
    pixmap = page.get_pixmap(dpi=OCR_RENDER_DPI, alpha=False)
    image = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(
        pixmap.height, pixmap.width, pixmap.n
    )
    if pixmap.n == 4:
        image = image[:, :, :3]
    return _recognized_text(engine.predict(np.ascontiguousarray(image)))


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
        if active_engine is None:
            try:
                with _engine_lock:
                    active_engine = _get_ocr_engine()
            except Exception:
                active_engine = None

        for page_number in sorted(required_pages):
            page_result = mutable_pages[page_number]
            if active_engine is None:
                mutable_pages[page_number] = page_result.model_copy(
                    update={"ocr_status": "failed"}
                )
                continue
            try:
                rendered_page = pdf.load_page(page_number - 1)
                ocr_text = _run_page_ocr(active_engine, rendered_page)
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
