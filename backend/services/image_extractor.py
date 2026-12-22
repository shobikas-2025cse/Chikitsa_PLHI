"""Validation and OCR input preparation for supported raster documents."""

from io import BytesIO
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageOps

from backend.schemas.documents import ExtractedPage, PdfExtractionData
from backend.services import ocr_service
from backend.services.ocr_worker import run_isolated_ocr

MAX_IMAGE_PIXELS = 40_000_000
SUPPORTED_IMAGE_EXTENSIONS: dict[str, set[str]] = {
    ".jpg": {"JPEG", "MPO"},
    ".jpeg": {"JPEG", "MPO"},
    ".png": {"PNG"},
}


class ImageValidationError(ValueError):
    """Raised when image bytes cannot safely be decoded as a supported image."""


def decode_image(image_bytes: bytes, filename: str) -> np.ndarray:
    extension = Path(filename).suffix.lower()
    expected_formats = SUPPORTED_IMAGE_EXTENSIONS.get(extension)
    if expected_formats is None or not image_bytes:
        raise ImageValidationError("Uploaded image is empty or unsupported")
    try:
        with Image.open(BytesIO(image_bytes)) as image:
            if image.format not in expected_formats:
                raise ImageValidationError("Uploaded image format is unsupported")
            if image.width <= 0 or image.height <= 0 or image.width * image.height > MAX_IMAGE_PIXELS:
                raise ImageValidationError("Uploaded image dimensions are unsupported")
            image.load()
            oriented = ImageOps.exif_transpose(image) or image
            if (
                oriented.width <= 0
                or oriented.height <= 0
                or oriented.width * oriented.height > MAX_IMAGE_PIXELS
            ):
                raise ImageValidationError("Uploaded image dimensions are unsupported")
            if oriented.mode in ("RGBA", "LA") or (
                oriented.mode == "P" and "transparency" in oriented.info
            ):
                rgba = oriented.convert("RGBA")
                rgb = Image.new("RGB", rgba.size, (255, 255, 255))
                rgb.paste(rgba, mask=rgba.split()[3])
            else:
                rgb = oriented.convert("RGB")
            return np.ascontiguousarray(np.asarray(rgb, dtype=np.uint8))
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
        if engine is not None:
            text = ocr_service._recognized_text(engine.predict(image_array))
        elif ocr_service._get_ocr_engine is not ocr_service._DEFAULT_GET_OCR_ENGINE:
            with ocr_service._engine_lock:
                active_engine = ocr_service._get_ocr_engine()
            text = ocr_service._recognized_text(active_engine.predict(image_array))
        else:
            text = run_isolated_ocr(image_array)
        result_page = page.model_copy(update={"text": text, "ocr_status": "completed"})
        return extraction.model_copy(
            update={"extraction_status": "completed", "pages": [result_page]}
        )
    except Exception:
        failed_page = page.model_copy(update={"ocr_status": "failed"})
        return extraction.model_copy(update={"pages": [failed_page]})
