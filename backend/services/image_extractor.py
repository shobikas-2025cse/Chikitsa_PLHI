"""Validation and OCR input preparation for supported raster documents."""

from io import BytesIO
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from backend.schemas.documents import ExtractedPage, PdfExtractionData
from backend.services.ocr_service import _get_ocr_engine, _recognized_text, _engine_lock

MAX_IMAGE_PIXELS = 40_000_000
SUPPORTED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png"}


class ImageValidationError(ValueError):
    """Raised when image bytes cannot safely be decoded as a supported image."""


def decode_image(image_bytes: bytes, filename: str) -> np.ndarray:
    extension = Path(filename).suffix.lower()
    if extension not in SUPPORTED_IMAGE_EXTENSIONS or not image_bytes:
        raise ImageValidationError("Uploaded image is empty or unsupported")
    try:
        with Image.open(BytesIO(image_bytes)) as image:
            if image.format not in {"JPEG", "PNG"}:
                raise ImageValidationError("Uploaded image format is unsupported")
            if image.width <= 0 or image.height <= 0 or image.width * image.height > MAX_IMAGE_PIXELS:
                raise ImageValidationError("Uploaded image dimensions are unsupported")
            image.load()
            return np.ascontiguousarray(np.asarray(image.convert("RGB"), dtype=np.uint8))
    except ImageValidationError:
        raise
    except Exception as exc:
        raise ImageValidationError("Uploaded image cannot be read") from exc


def extract_text_from_image(
    image_array: np.ndarray,
    filename: str,
    *,
    engine: Any | None = None,
) -> PdfExtractionData:
    """Run PaddleOCR on a decoded RGB image and return the shared page contract."""
    page = ExtractedPage(page_number=1, text="", ocr_required=True)
    extraction = PdfExtractionData(
        filename=Path(filename).name or "document",
        total_pages=1,
        extraction_status="ocr_required",
        ocr_required=True,
        pages=[page],
    )
    try:
        active_engine = engine
        if active_engine is None:
            with _engine_lock:
                active_engine = _get_ocr_engine()
        text = _recognized_text(active_engine.predict(image_array))
        result_page = page.model_copy(update={"text": text, "ocr_status": "completed"})
        return extraction.model_copy(
            update={"extraction_status": "completed", "pages": [result_page]}
        )
    except Exception:
        failed_page = page.model_copy(update={"ocr_status": "failed"})
        return extraction.model_copy(update={"pages": [failed_page]})
