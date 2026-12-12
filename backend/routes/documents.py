from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.concurrency import run_in_threadpool

from backend.dependencies.auth import get_authenticated_user
from backend.schemas.documents import (
    PdfExtractionData,
    PdfExtractionResponse,
    StructuredExtractionResponse,
)
from backend.services.ai_extraction_service import (
    SUPPORTED_DOCUMENT_TYPES,
    AiConfigurationError,
    AiProviderError,
    AiResponseFormatError,
    AiTimeoutError,
    EmptyExtractedTextError,
    UnsupportedDocumentTypeError,
    extract_structured_medical_data,
)
from backend.services.pdf_extractor import (
    MAX_PDF_UPLOAD_BYTES,
    PdfExtractionError,
    PdfPayloadTooLargeError,
    PdfValidationError,
    extract_text_from_pdf,
)
from backend.services.ocr_service import extract_ocr_text

router = APIRouter(prefix="/documents", tags=["documents"])

_ALLOWED_PDF_CONTENT_TYPES = {
    "application/pdf",
    "application/x-pdf",
    "application/octet-stream",
}
_READ_CHUNK_SIZE = 1024 * 1024  # 1 MB
_MAX_UPLOAD_MB = MAX_PDF_UPLOAD_BYTES // (1024 * 1024)


async def _read_bounded_upload(file: UploadFile, max_bytes: int) -> bytes:
    chunks: list[bytes] = []
    total_bytes = 0
    while True:
        chunk = await file.read(_READ_CHUNK_SIZE)
        if not chunk:
            break
        total_bytes += len(chunk)
        if total_bytes > max_bytes:
            raise PdfPayloadTooLargeError(
                f"PDF file exceeds the {_MAX_UPLOAD_MB} MB upload limit."
            )
        chunks.append(chunk)
    return b"".join(chunks)


async def _extract_pdf_from_upload(file: UploadFile) -> PdfExtractionData:
    raw_filename = (file.filename or "").strip()
    safe_filename = Path(raw_filename).name if raw_filename else "document.pdf"

    if not safe_filename.lower().endswith(".pdf"):
        await file.close()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files (.pdf) are supported.",
        )

    content_type = (file.content_type or "").split(";")[0].strip().lower()
    if content_type and content_type not in _ALLOWED_PDF_CONTENT_TYPES:
        await file.close()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid file content type. Please upload a PDF file.",
        )

    try:
        pdf_bytes = await _read_bounded_upload(file, MAX_PDF_UPLOAD_BYTES)
        extraction_data = await run_in_threadpool(
            extract_text_from_pdf,
            pdf_bytes,
            safe_filename,
        )
        return await run_in_threadpool(extract_ocr_text, pdf_bytes, extraction_data)
    except PdfPayloadTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except PdfValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except PdfExtractionError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc
    finally:
        await file.close()


@router.post("/extract-text", response_model=PdfExtractionResponse)
async def extract_pdf_text(
    _current_user: Annotated[dict, Depends(get_authenticated_user)],
    file: UploadFile = File(...),
) -> PdfExtractionResponse:
    """Extract page-wise text from an uploaded PDF without persisting data."""
    extraction_data = await _extract_pdf_from_upload(file)

    failed_pages = [page.page_number for page in extraction_data.pages if page.ocr_status == "failed"]
    message = (
        f"PDF text extracted; OCR failed for page(s): {', '.join(map(str, failed_pages))}"
        if failed_pages
        else "PDF text extracted successfully"
    )

    return PdfExtractionResponse(
        success=True,
        message=message,
        data=extraction_data,
    )


@router.post("/extract-structured", response_model=StructuredExtractionResponse)
async def extract_structured_document(
    _current_user: Annotated[dict, Depends(get_authenticated_user)],
    document_type: str = Form(...),
    file: UploadFile = File(...),
) -> StructuredExtractionResponse:
    """Extract structured prescription or lab report JSON from an uploaded PDF."""
    normalized_type = document_type.strip().lower()
    if normalized_type not in SUPPORTED_DOCUMENT_TYPES:
        await file.close()
        allowed = ", ".join(SUPPORTED_DOCUMENT_TYPES)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported document_type. Allowed values: {allowed}.",
        )

    pdf_data = await _extract_pdf_from_upload(file)

    failed_pages = [page.page_number for page in pdf_data.pages if page.ocr_status == "failed"]
    if failed_pages and not any(page.text.strip() for page in pdf_data.pages):
        # A failed OCR pass should be a reviewable, safe response rather than an
        # upstream or internal server error. No medical fields are fabricated.
        from backend.schemas.documents import ExtractedMedicalFields, StructuredExtractionData

        structured_data = StructuredExtractionData(
            filename=pdf_data.filename,
            document_type=normalized_type,
            extraction_status="needs_review",
            verification_status="pending_user_confirmation",
            total_pages=pdf_data.total_pages,
            ocr_required=True,
            ocr_required_pages=[page.page_number for page in pdf_data.pages if page.ocr_required],
            ocr_failed_pages=failed_pages,
            extracted_fields=ExtractedMedicalFields(),
            warnings=[
                f"OCR could not process page(s): {', '.join(map(str, failed_pages))}. "
                "No structured fields were extracted; please review the document."
            ],
        )
        return StructuredExtractionResponse(
            success=True,
            message="OCR could not read one or more pages; user review required",
            data=structured_data,
        )

    try:
        structured_data = await run_in_threadpool(
            extract_structured_medical_data,
            pdf_data,
            normalized_type,
        )
    except UnsupportedDocumentTypeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except EmptyExtractedTextError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except AiConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except AiTimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail=str(exc),
        ) from exc
    except (AiResponseFormatError, AiProviderError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    message = (
        "Structured medical data extracted; user review required"
        if structured_data.extraction_status == "needs_review"
        else "Structured medical data extracted successfully"
    )

    return StructuredExtractionResponse(
        success=True,
        message=message,
        data=structured_data,
    )
