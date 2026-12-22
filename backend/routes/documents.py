from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from fastapi.concurrency import run_in_threadpool

from backend.dependencies.auth import get_authenticated_user, get_current_user_supabase_client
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
from backend.schemas.documents import (
    DocumentDetailResponse,
    DocumentListResponse,
    DocumentRecoveryResponse,
    PdfExtractionData,
    PdfExtractionResponse,
    StructuredExtractionResponse,
    PersistedDocumentResponse,
    ConfirmDocumentRequest,
    ConfirmDocumentResponse,
    StructuredExtractionData,
    PrescriptionConfirmationResponse,
    PrescriptionRejectionResponse,
    SaveDocumentReportDateRequest,
    SaveDocumentReportDateResponse,
    UpdateDocumentDisplayNameRequest,
    UpdateDocumentDisplayNameResponse,
    UpdateLabReviewResultsRequest,
    UpdateLabReviewResultsResponse,
)
from backend.services.document_naming import (
    generate_display_name,
    infer_report_category_from_fields,
    sanitize_original_filename,
)
from backend.services.document_persistence_service import (
    DOCUMENT_TYPES,
    PersistenceError,
    confirm_document,
    confirm_prescription_document,
    get_pending_document_for_retry,
    get_user_document_detail,
    get_user_document_file,
    list_user_documents,
    recover_user_document,
    reject_prescription_document,
    save_document_report_date,
    persist_document,
    update_document_display_name,
    update_document_extraction,
    update_lab_review_results,
    require_owned_profile,
    validate_confirmation_matches_extraction,
    validate_document,
)
from backend.services.report_date import normalize_report_date
from backend.services.pdf_extractor import (
    MAX_PDF_UPLOAD_BYTES,
    PdfExtractionError,
    PdfPayloadTooLargeError,
    PdfValidationError,
    extract_text_from_pdf,
)
from backend.services.ocr_service import extract_ocr_text
from backend.services.image_extractor import (
    ImageValidationError, decode_image, extract_text_from_image,
)
from backend.services.missing_field_recovery import (
    prepare_visual_page_bytes,
    recover_missing_fields,
)

from uuid import UUID

router = APIRouter(prefix="/documents", tags=["documents"])


_DEFAULT_EXTRACT_STRUCTURED = extract_structured_medical_data
_DEFAULT_RECOVER_MISSING_FIELDS = recover_missing_fields


def _should_run_recovery() -> bool:
    return (
        extract_structured_medical_data is _DEFAULT_EXTRACT_STRUCTURED
        or recover_missing_fields is not _DEFAULT_RECOVER_MISSING_FIELDS
    )


async def _run_structured_extraction_for_document(
    *,
    pdf_data: PdfExtractionData,
    normalized_type: str,
    document_bytes: bytes,
    file_extension: str,
) -> StructuredExtractionData:
    """Run structured extraction with visual cross-checking for images and scanned PDFs."""
    if extract_structured_medical_data is not _DEFAULT_EXTRACT_STRUCTURED:
        return await run_in_threadpool(
            extract_structured_medical_data,
            pdf_data,
            normalized_type,
        )

    visual_pages = await run_in_threadpool(
        prepare_visual_page_bytes,
        pdf_data=pdf_data,
        document_bytes=document_bytes,
        file_extension=file_extension,
    )
    if visual_pages:
        return await run_in_threadpool(
            lambda: extract_structured_medical_data(
                pdf_data,
                normalized_type,
                visual_pages=visual_pages,
            )
        )
    return await run_in_threadpool(
        extract_structured_medical_data,
        pdf_data,
        normalized_type,
    )


def _extracted_report_date(extraction: StructuredExtractionData) -> str | None:
    """Return one normalized report date; never substitute an upload date."""
    doc_date = normalize_report_date(getattr(extraction, "report_date", None))
    if extraction.document_type != "lab_report":
        return doc_date
    raw_dates = {
        normalize_report_date(item.report_date)
        for item in extraction.extracted_fields.lab_results
        if isinstance(item.report_date, str) and item.report_date.strip()
    }
    if None in raw_dates or len(raw_dates) > 1:
        return None
    if len(raw_dates) == 1:
        return next(iter(raw_dates))
    return doc_date

def _with_resolved_display_name(
    extracted: StructuredExtractionData,
    *,
    profile_name: str | None,
    fallback_file_name: str,
) -> tuple[StructuredExtractionData, str]:
    """Compute canonical Patient – Provider – Document Type display_name cleanly."""
    category = extracted.report_category or infer_report_category_from_fields(
        extracted.document_type,
        extracted.extracted_fields,
    )
    display_name = generate_display_name(
        patient_name=extracted.patient_name or profile_name,
        provider_name=extracted.provider_name,
        report_category=category,
        document_type=extracted.document_type,
        fallback_file_name=fallback_file_name,
    )
    if extracted.display_name != display_name:
        extracted = extracted.model_copy(update={"display_name": display_name})
    return extracted, display_name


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
    safe_filename = sanitize_original_filename(file.filename, default="document.pdf")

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


async def _extract_document_from_upload(
    file: UploadFile,
) -> tuple[bytes, str, str, PdfExtractionData]:
    """Validate a supported document and dispatch PDF text or raster OCR."""
    filename = sanitize_original_filename(file.filename, default="document")
    content_type = (file.content_type or "").split(";")[0].strip().lower()
    try:
        document_bytes = await _read_bounded_upload(file, MAX_PDF_UPLOAD_BYTES)
        normalized_type, extension = validate_document(document_bytes, content_type, filename)
        if extension == ".pdf":
            extracted = await run_in_threadpool(extract_text_from_pdf, document_bytes, filename)
            extracted = await run_in_threadpool(extract_ocr_text, document_bytes, extracted)
        else:
            image_array = await run_in_threadpool(decode_image, document_bytes, filename)
            extracted = await run_in_threadpool(extract_text_from_image, image_array, filename)
        return document_bytes, normalized_type, extension, extracted
    except (PdfPayloadTooLargeError, OverflowError) as exc:
        raise HTTPException(status_code=413, detail="Document exceeds the 10 MB upload limit.") from exc
    except (PdfValidationError, ImageValidationError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        await file.close()


def _reviewable_empty_extraction(
    extraction_data: PdfExtractionData, document_type: str,
) -> StructuredExtractionData:
    from backend.schemas.documents import ExtractedMedicalFields

    failed_pages = [page.page_number for page in extraction_data.pages if page.ocr_status == "failed"]
    if failed_pages:
        warning = "OCR could not process page(s): " + ", ".join(map(str, failed_pages)) + ". No structured fields were extracted."
    else:
        warning = "OCR found no readable text. No structured fields were extracted."
    return StructuredExtractionData(
        filename=extraction_data.filename,
        document_type=document_type,
        extraction_status="needs_review",
        verification_status="pending_user_confirmation",
        total_pages=extraction_data.total_pages,
        ocr_required=True,
        ocr_required_pages=[page.page_number for page in extraction_data.pages if page.ocr_required],
        ocr_failed_pages=failed_pages,
        extracted_fields=ExtractedMedicalFields(),
        display_name=extraction_data.filename,
        warnings=[warning],
    )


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
    """Extract structured prescription or lab report data from a supported document."""
    normalized_type = document_type.strip().lower()
    if normalized_type not in SUPPORTED_DOCUMENT_TYPES:
        await file.close()
        allowed = ", ".join(SUPPORTED_DOCUMENT_TYPES)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported document_type. Allowed values: {allowed}.",
        )

    _, _, _, pdf_data = await _extract_document_from_upload(file)

    failed_pages = [page.page_number for page in pdf_data.pages if page.ocr_status == "failed"]
    if not any(page.text.strip() for page in pdf_data.pages):
        # A failed OCR pass should be a reviewable, safe response rather than an
        # upstream or internal server error. No medical fields are fabricated.
        structured_data = _reviewable_empty_extraction(pdf_data, normalized_type)
        return StructuredExtractionResponse(
            success=True,
            message="OCR did not return readable text; user review required",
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


@router.post("", response_model=PersistedDocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_and_extract_document(
    user: Annotated[dict, Depends(get_authenticated_user)],
    supabase: Annotated[object, Depends(get_current_user_supabase_client)],
    profile_id: UUID = Form(...),
    document_id: UUID | None = Form(default=None),
    document_type: str = Form(...),
    file: UploadFile = File(...),
) -> PersistedDocumentResponse:
    normalized_type = document_type.strip().lower()

    if normalized_type not in SUPPORTED_DOCUMENT_TYPES:
        raise HTTPException(status_code=400, detail="Unsupported document_type")

    try:
        document_bytes, content_type, file_extension, pdf_data = (
            await _extract_document_from_upload(file)
        )
    except PdfPayloadTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc

    try:
        profile_name = await run_in_threadpool(
            require_owned_profile, supabase, profile_id, user["id"]
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    filename = pdf_data.filename

    # STEP 1: Save the original document before calling Gemini.
    try:
        document_id, storage_path = await run_in_threadpool(
            persist_document,
            supabase,
            user_id=user["id"],
            profile_id=profile_id,
            document_type=normalized_type,
            file_name=filename,
            pdf_bytes=document_bytes,
            content_type=content_type,
            file_extension=file_extension,
            document_id=document_id,
            display_name=filename,
            extraction=None,
            extraction_status="pending",
        )
    except PersistenceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    # STEP 2: Extract the document, then run targeted missing-field recovery if needed.
    ocr_failed = any(getattr(page, "ocr_status", None) == "failed" for page in pdf_data.pages)
    can_extract_visually = (
        extract_structured_medical_data is _DEFAULT_EXTRACT_STRUCTURED
        and file_extension != ".pdf"
        and not ocr_failed
    )
    if not any(page.text.strip() for page in pdf_data.pages) and not can_extract_visually:
        extracted = _reviewable_empty_extraction(pdf_data, normalized_type)
    else:
        try:
            extracted = await _run_structured_extraction_for_document(
                pdf_data=pdf_data,
                normalized_type=normalized_type,
                document_bytes=document_bytes,
                file_extension=file_extension,
            )
        except (
            AiConfigurationError,
            AiTimeoutError,
            AiProviderError,
            AiResponseFormatError,
        ):
            # Keep the original document and its pending database row.
            return PersistedDocumentResponse(
                message=(
                    "Document saved successfully, but AI extraction is temporarily "
                    "unavailable. The document has not been lost."
                ),
                document_id=document_id,
                profile_id=profile_id,
                storage_path=storage_path,
                file_name=filename,
                display_name=filename,
                extraction_status="pending",
                extraction=None,
            )

    if _should_run_recovery():
        extracted = await run_in_threadpool(
            recover_missing_fields,
            extraction=extracted,
            pdf_data=pdf_data,
            document_bytes=document_bytes,
            file_extension=file_extension,
            profile_name=profile_name,
        )

    # STEP 3: Save extraction and enable the existing review workflow.
    report_date = _extracted_report_date(extracted)
    extracted, display_name = _with_resolved_display_name(
        extracted,
        profile_name=profile_name,
        fallback_file_name=filename,
    )
    try:
        await run_in_threadpool(
            update_document_extraction,
            supabase,
            document_id=document_id,
            extraction=extracted.model_dump(mode="json"),
            report_date=report_date,
            display_name=display_name,
        )
    except PersistenceError:
        # The document remains safely stored with pending status.
        return PersistedDocumentResponse(
            message=(
                "Document saved successfully, but extraction results could not "
                "be saved. The document remains pending."
            ),
            document_id=document_id,
            profile_id=profile_id,
            storage_path=storage_path,
            file_name=filename,
            display_name=filename,
            extraction_status="pending",
            extraction=None,
        )

    return PersistedDocumentResponse(
        message="Document uploaded and extracted; confirmation is required.",
        document_id=document_id,
        profile_id=profile_id,
        storage_path=storage_path,
        file_name=filename,
        display_name=display_name,
        report_date=report_date,
        extraction_status="pending_confirmation",
        extraction=extracted,
    )


@router.get("", response_model=DocumentListResponse)
def list_documents(
    user: Annotated[dict, Depends(get_authenticated_user)],
    supabase: Annotated[object, Depends(get_current_user_supabase_client)],
    profile_id: UUID | None = Query(default=None),
) -> DocumentListResponse:
    """List uploaded medical documents for the authenticated user's owned profiles."""
    try:
        result = list_user_documents(supabase, user_id=user["id"], profile_id=profile_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PersistenceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return DocumentListResponse(**result)


@router.get("/{document_id}", response_model=DocumentDetailResponse)
def get_document_detail(
    document_id: UUID,
    user: Annotated[dict, Depends(get_authenticated_user)],
    supabase: Annotated[object, Depends(get_current_user_supabase_client)],
) -> DocumentDetailResponse:
    """Return full lifecycle metadata, extracted payload, and verified records for an owned document."""
    try:
        result = get_user_document_detail(supabase, document_id=document_id, user_id=user["id"])
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PersistenceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return DocumentDetailResponse(**result)


@router.get("/{document_id}/file")
async def download_document_file(
    document_id: UUID,
    user: Annotated[dict, Depends(get_authenticated_user)],
    supabase: Annotated[object, Depends(get_current_user_supabase_client)],
) -> Response:
    """Stream the original private PDF or image file only to the authenticated owner."""
    try:
        file_bytes, content_type, safe_name = await run_in_threadpool(
            get_user_document_file,
            supabase,
            document_id=document_id,
            user_id=user["id"],
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PersistenceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return Response(
        content=file_bytes,
        media_type=content_type,
        headers={
            "Content-Disposition": f'inline; filename="{safe_name}"',
            "Cache-Control": "private, no-store",
        },
    )


@router.post("/{document_id}/recover", response_model=DocumentRecoveryResponse)
def recover_document(
    document_id: UUID,
    user: Annotated[dict, Depends(get_authenticated_user)],
    supabase: Annotated[object, Depends(get_current_user_supabase_client)],
) -> DocumentRecoveryResponse:
    """Safely inspect and repair missing storage link or inconsistent document status."""
    try:
        result = recover_user_document(supabase, document_id=document_id, user_id=user["id"])
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PersistenceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return DocumentRecoveryResponse(**result)


@router.patch("/{document_id}/display-name", response_model=UpdateDocumentDisplayNameResponse)
def rename_document_display_name(
    document_id: UUID,
    body: UpdateDocumentDisplayNameRequest,
    user: Annotated[dict, Depends(get_authenticated_user)],
    supabase: Annotated[object, Depends(get_current_user_supabase_client)],
) -> UpdateDocumentDisplayNameResponse:
    """Update only the human-readable display_name on an owned document without modifying the original file."""
    try:
        result = update_document_display_name(
            supabase,
            document_id=document_id,
            user_id=user["id"],
            display_name=body.display_name,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="Document not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except PersistenceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return UpdateDocumentDisplayNameResponse(document_id=document_id, **result)


@router.post(
    "/{document_id}/retry-extraction",
    response_model=PersistedDocumentResponse,
)
async def retry_document_extraction(
    document_id: UUID,
    user: Annotated[dict, Depends(get_authenticated_user)],
    supabase: Annotated[object, Depends(get_current_user_supabase_client)],
) -> PersistedDocumentResponse:
    """Retry extraction using the original document already saved in storage."""
    try:
        document, document_bytes = await run_in_threadpool(
            get_pending_document_for_retry,
            supabase,
            document_id=document_id,
            user_id=user["id"],
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except PersistenceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    filename = document["file_name"]
    expected_doc_type = DOCUMENT_TYPES.get(Path(filename).suffix.lower())
    expected_mime = expected_doc_type[0] if expected_doc_type else None

    try:
        _, extension = validate_document(
            document_bytes,
            expected_mime,
            filename,
        )

        if extension == ".pdf":
            pdf_data = await run_in_threadpool(
                extract_text_from_pdf,
                document_bytes,
                filename,
            )
            pdf_data = await run_in_threadpool(
                extract_ocr_text,
                document_bytes,
                pdf_data,
            )
        else:
            image_array = await run_in_threadpool(
                decode_image,
                document_bytes,
                filename,
            )
            pdf_data = await run_in_threadpool(
                extract_text_from_image,
                image_array,
                filename,
            )
    except (PdfValidationError, ImageValidationError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except PdfExtractionError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    normalized_type = document["document_type"]

    ocr_failed = any(getattr(page, "ocr_status", None) == "failed" for page in pdf_data.pages)
    can_extract_visually = (
        extract_structured_medical_data is _DEFAULT_EXTRACT_STRUCTURED
        and extension != ".pdf"
        and not ocr_failed
    )
    if not any(page.text.strip() for page in pdf_data.pages) and not can_extract_visually:
        extracted = _reviewable_empty_extraction(pdf_data, normalized_type)
    else:
        try:
            extracted = await _run_structured_extraction_for_document(
                pdf_data=pdf_data,
                normalized_type=normalized_type,
                document_bytes=document_bytes,
                file_extension=extension,
            )
        except (
            AiConfigurationError,
            AiTimeoutError,
            AiProviderError,
            AiResponseFormatError,
        ):
            return PersistedDocumentResponse(
                message=(
                    "The original document is still saved, but AI extraction "
                    "is temporarily unavailable. You can retry later."
                ),
                document_id=document_id,
                profile_id=UUID(str(document["profile_id"])),
                storage_path=document["storage_path"],
                file_name=filename,
                display_name=document.get("display_name") or filename,
                extraction_status="pending",
                extraction=None,
            )

    report_date = _extracted_report_date(extracted)
    profile_name = await run_in_threadpool(
        require_owned_profile,
        supabase,
        UUID(str(document["profile_id"])),
        user["id"],
    )
    if _should_run_recovery():
        extracted = await run_in_threadpool(
            recover_missing_fields,
            extraction=extracted,
            pdf_data=pdf_data,
            document_bytes=document_bytes,
            file_extension=extension,
            profile_name=profile_name,
        )
    report_date = _extracted_report_date(extracted)
    extracted, display_name = _with_resolved_display_name(
        extracted,
        profile_name=profile_name,
        fallback_file_name=filename,
    )
    try:
        await run_in_threadpool(
            update_document_extraction,
            supabase,
            document_id=document_id,
            extraction=extracted.model_dump(mode="json"),
            report_date=report_date,
            display_name=display_name,
        )
    except PersistenceError:
        return PersistedDocumentResponse(
            message="Extraction could not be saved. The original document remains pending.",
            document_id=document_id,
            profile_id=UUID(str(document["profile_id"])),
            storage_path=document["storage_path"],
            file_name=filename,
            display_name=filename,
            extraction_status="pending",
            extraction=None,
        )

    return PersistedDocumentResponse(
        message="Document extracted successfully. Please review and confirm the results.",
        document_id=document_id,
        profile_id=UUID(str(document["profile_id"])),
        storage_path=document["storage_path"],
        file_name=filename,
        display_name=display_name,
        report_date=report_date,
        extraction_status="pending_confirmation",
        extraction=extracted,
    )

@router.patch("/{document_id}/lab-results", response_model=UpdateLabReviewResultsResponse)
def save_lab_review_corrections(
    document_id: UUID,
    body: UpdateLabReviewResultsRequest,
    user: Annotated[dict, Depends(get_authenticated_user)],
    supabase: Annotated[object, Depends(get_current_user_supabase_client)],
) -> UpdateLabReviewResultsResponse:
    """Save user-corrected laboratory review rows while retaining original OCR evidence."""
    try:
        updated_extraction = update_lab_review_results(
            supabase,
            document_id=document_id,
            user_id=user["id"],
            results=[item.model_dump(mode="json") for item in body.results],
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="Document not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except PersistenceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return UpdateLabReviewResultsResponse(
        document_id=document_id,
        extraction=StructuredExtractionData.model_validate(updated_extraction),
    )


@router.post("/{document_id}/confirm", response_model=ConfirmDocumentResponse)
def confirm_extracted_document(
    document_id: UUID,
    body: ConfirmDocumentRequest,
    user: Annotated[dict, Depends(get_authenticated_user)],
    supabase: Annotated[object, Depends(get_current_user_supabase_client)],
) -> ConfirmDocumentResponse:
    try:
        records = [record.model_dump(mode="json") for record in body.records]
        excluded_count = validate_confirmation_matches_extraction(
            supabase, user_id=user["id"], document_id=document_id, records=records,
        )
        if excluded_count == -1:
            return ConfirmDocumentResponse(
                document_id=document_id,
                status="already_confirmed",
                records_inserted=0,
                pending_excluded_count=0,
            )
        result = confirm_document(
            supabase, document_id=document_id, records=records,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except PersistenceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return ConfirmDocumentResponse(
        document_id=document_id,
        pending_excluded_count=excluded_count if result.get("status") == "confirmed" else 0,
        **result,
    )


@router.post(
    "/{document_id}/report-date",
    response_model=SaveDocumentReportDateResponse,
)
def save_lab_report_date(
    document_id: UUID,
    body: SaveDocumentReportDateRequest,
    user: Annotated[dict, Depends(get_authenticated_user)],
    supabase: Annotated[object, Depends(get_current_user_supabase_client)],
) -> SaveDocumentReportDateResponse:
    """Save an explicitly user-confirmed date on an owned lab report."""
    try:
        result = save_document_report_date(
            supabase,
            document_id=document_id,
            user_id=user["id"],
            report_date=body.report_date,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="Document not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except PersistenceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return SaveDocumentReportDateResponse(document_id=document_id, **result)


@router.post(
    "/{document_id}/prescription/confirm",
    response_model=PrescriptionConfirmationResponse,
)
def confirm_prescription(
    document_id: UUID,
    _user: Annotated[dict, Depends(get_authenticated_user)],
    supabase: Annotated[object, Depends(get_current_user_supabase_client)],
) -> PrescriptionConfirmationResponse:
    # No client medication payload is accepted. The RPC locks the owned
    # document and reads medications only from its persisted extraction JSON.
    try:
        result = confirm_prescription_document(supabase, document_id=document_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except PersistenceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return PrescriptionConfirmationResponse(document_id=document_id, **result)


@router.post(
    "/{document_id}/prescription/reject",
    response_model=PrescriptionRejectionResponse,
)
def reject_prescription(
    document_id: UUID,
    _user: Annotated[dict, Depends(get_authenticated_user)],
    supabase: Annotated[object, Depends(get_current_user_supabase_client)],
) -> PrescriptionRejectionResponse:
    try:
        result = reject_prescription_document(supabase, document_id=document_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except PersistenceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return PrescriptionRejectionResponse(document_id=document_id, **result)
