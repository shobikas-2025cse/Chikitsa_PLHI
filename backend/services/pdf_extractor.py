import pymupdf

from backend.schemas.documents import ExtractedPage, PdfExtractionData

MAX_PDF_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
PDF_MAGIC_HEADER = b"%PDF-"
MIN_PAGE_NON_WHITESPACE_CHARS = 20
MIN_SPARSE_IMAGE_PAGE_CHARS = 120


class PdfValidationError(Exception):
    """Raised when an uploaded file is empty, unsupported, encrypted, or corrupted."""


class PdfPayloadTooLargeError(Exception):
    """Raised when an uploaded PDF exceeds the maximum allowed byte size."""


class PdfExtractionError(Exception):
    """Raised when PyMuPDF encounters an unexpected failure during text extraction."""


def _count_non_whitespace(text: str) -> int:
    return len("".join(text.split()))


def extract_text_from_pdf(pdf_bytes: bytes, filename: str = "document.pdf") -> PdfExtractionData:
    """Extract page-wise text from PDF bytes using PyMuPDF.

    Detects image-only or low-text PDFs and marks ``ocr_required=True`` without
    performing OCR or persisting any data.
    """
    if not pdf_bytes:
        raise PdfValidationError("Uploaded PDF file is empty.")

    if len(pdf_bytes) > MAX_PDF_UPLOAD_BYTES:
        max_mb = MAX_PDF_UPLOAD_BYTES // (1024 * 1024)
        raise PdfPayloadTooLargeError(f"PDF file exceeds the {max_mb} MB upload limit.")

    if PDF_MAGIC_HEADER not in pdf_bytes[:1024]:
        raise PdfValidationError("Uploaded file is not a valid PDF document.")

    safe_filename = filename.strip() or "document.pdf"

    try:
        doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    except Exception as exc:
        raise PdfValidationError("Invalid or corrupted PDF file.") from exc

    try:
        if doc.needs_pass:
            raise PdfValidationError("Password-protected PDFs are not supported.")

        total_pages = doc.page_count
        if total_pages <= 0:
            raise PdfValidationError("PDF contains no readable pages.")

        pages: list[ExtractedPage] = []

        for page_index in range(total_pages):
            page = doc.load_page(page_index)
            extracted_text = (page.get_text("text") or "").strip()
            non_ws_len = _count_non_whitespace(extracted_text)
            has_images = bool(page.get_images(full=False))
            page_ocr_required = (
                non_ws_len < MIN_PAGE_NON_WHITESPACE_CHARS
                or (has_images and non_ws_len < MIN_SPARSE_IMAGE_PAGE_CHARS)
            )
            pages.append(
                ExtractedPage(
                    page_number=page_index + 1,
                    text=extracted_text,
                    ocr_required=page_ocr_required,
                )
            )
    except PdfValidationError:
        raise
    except Exception as exc:
        raise PdfExtractionError("Failed to extract text from PDF.") from exc
    finally:
        doc.close()

    ocr_required = any(page.ocr_required for page in pages)
    extraction_status = "ocr_required" if ocr_required else "completed"

    return PdfExtractionData(
        filename=safe_filename,
        total_pages=total_pages,
        extraction_status=extraction_status,
        ocr_required=ocr_required,
        pages=pages,
    )
