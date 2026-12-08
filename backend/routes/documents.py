"""Document upload, background AI extraction, verification, timeline, reminders, and alerts."""

from __future__ import annotations

import logging
from typing import Any, Literal

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    status,
)

from backend.config import Settings, get_settings
from backend.dependencies import get_extractor, get_store
from backend.schemas.common import JobStatusResponse, PaginatedResponse
from backend.schemas.documents import (
    AlertResponse,
    DocumentResponse,
    DocumentUploadResponse,
    ExtractionResponse,
    ExtractionVerifyRequest,
    ReminderCreateRequest,
    ReminderResponse,
    SignedUrlResponse,
    TimelineEventResponse,
)
from backend.security import AuthenticatedUser, get_current_user, rate_limiter
from backend.services.audit import record_audit_event
from backend.services.gemini_service import AIServiceUnavailableError, GeminiExtractor
from backend.services.storage_validation import validate_upload_bytes
from backend.services.store import DataStore

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["health-records"])


async def _run_extraction_job(
    *,
    store: DataStore,
    extractor: GeminiExtractor,
    model_name: str,
    owner_user_id: str,
    document_id: str,
    job_id: str,
    file_bytes: bytes,
    mime_type: str,
) -> None:
    """Background worker calling Gemini without blocking the HTTP upload response."""
    try:
        await store.update_job(job_id, "running")
        await store.update_document_status(owner_user_id, document_id, "processing")
        extracted = await extractor.extract_document(file_bytes=file_bytes, mime_type=mime_type)
        await store.create_extraction(
            owner_user_id,
            {
                "document_id": document_id,
                "model_name": model_name,
                "raw_extracted_json": extracted,
            },
        )
        await store.update_document_status(owner_user_id, document_id, "awaiting_verification")
        await store.update_job(job_id, "succeeded")
    except AIServiceUnavailableError as exc:
        await store.update_document_status(owner_user_id, document_id, "failed")
        await store.update_job(job_id, "failed", error_message=exc.user_message)
    except Exception:
        logger.exception(
            "Unexpected error in extraction background job",
            extra={"extra_fields": {"job_id": job_id, "document_id": document_id}},
        )
        await store.update_document_status(owner_user_id, document_id, "failed")
        await store.update_job(
            job_id,
            "failed",
            error_message="Extraction could not be completed. Please retry.",
        )


@router.post(
    "/documents/upload",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    document_type: Literal["prescription", "lab_report", "bill", "discharge_summary", "other"] = Form(
        default="prescription"
    ),
    family_member_id: str | None = Form(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    store: DataStore = Depends(get_store),
    extractor: GeminiExtractor = Depends(get_extractor),
) -> DocumentUploadResponse:
    """Validate upload, persist to private storage, and queue async Gemini extraction."""
    rate_limiter.check(
        f"upload:{current_user.user_id}",
        limit=settings.rate_limit_upload_per_minute,
        window_seconds=60,
    )

    if not await store.has_active_consent(current_user.user_id, "document_upload"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Document upload consent is required before uploading health records.",
        )
    if not await store.has_active_consent(current_user.user_id, "ai_processing"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="AI processing consent is required before extracting document contents.",
        )

    raw_bytes = await file.read(settings.max_upload_bytes + 1)
    validated = validate_upload_bytes(
        payload=raw_bytes,
        declared_content_type=file.content_type,
        original_filename=file.filename,
        owner_user_id=current_user.user_id,
        max_bytes=settings.max_upload_bytes,
    )

    await store.check_and_increment_ai_quota(
        current_user.user_id, settings.daily_ai_quota_per_user
    )

    await store.upload_object(validated.storage_path, raw_bytes, validated.mime_type)
    doc = await store.create_document(
        current_user.user_id,
        {
            "family_member_id": family_member_id,
            "document_type": document_type,
            "storage_bucket": settings.supabase_storage_bucket,
            "storage_path": validated.storage_path,
            "original_filename_sanitized": validated.sanitized_filename,
            "mime_type": validated.mime_type,
            "byte_size": validated.byte_size,
            "sha256_hex": validated.sha256_hex,
            "extraction_status": "pending",
        },
    )
    job = await store.create_job(current_user.user_id, "document_extraction", doc["id"])
    await record_audit_event(
        store,
        user_id=current_user.user_id,
        action="document.upload",
        resource_type="document",
        resource_id=doc["id"],
        metadata={"mime_type": validated.mime_type, "byte_size": validated.byte_size},
    )

    background_tasks.add_task(
        _run_extraction_job,
        store=store,
        extractor=extractor,
        model_name=settings.gemini_model,
        owner_user_id=current_user.user_id,
        document_id=doc["id"],
        job_id=job["id"],
        file_bytes=raw_bytes,
        mime_type=validated.mime_type,
    )

    return DocumentUploadResponse(
        document=DocumentResponse(**doc),
        job_id=job["id"],
        message="Document uploaded safely and queued for AI extraction.",
    )


@router.get("/documents", response_model=PaginatedResponse[DocumentResponse])
async def list_documents(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    store: DataStore = Depends(get_store),
) -> PaginatedResponse[DocumentResponse]:
    """List documents owned strictly by the authenticated user."""
    rate_limiter.check(f"api:{current_user.user_id}", settings.rate_limit_api_per_minute, 60)
    rows, total = await store.list_documents(current_user.user_id, limit=limit, offset=offset)
    return PaginatedResponse(
        items=[DocumentResponse(**r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/documents/{document_id}/signed-url", response_model=SignedUrlResponse)
async def get_document_signed_url(
    document_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    store: DataStore = Depends(get_store),
) -> SignedUrlResponse:
    """Issue a short-lived signed URL for a private health document."""
    doc = await store.get_document(current_user.user_id, document_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    signed_url = await store.create_signed_url(doc["storage_path"], settings.signed_url_ttl_seconds)
    await record_audit_event(
        store,
        user_id=current_user.user_id,
        action="document.signed_url",
        resource_type="document",
        resource_id=document_id,
    )
    return SignedUrlResponse(
        document_id=document_id,
        signed_url=signed_url,
        expires_in_seconds=settings.signed_url_ttl_seconds,
    )


@router.get("/jobs/{job_id}", response_model=JobStatusResponse)
async def get_job_status(
    job_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: DataStore = Depends(get_store),
) -> JobStatusResponse:
    """Poll status of an async document extraction job."""
    job = await store.get_job(current_user.user_id, job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    return JobStatusResponse(**job)


@router.get("/extractions/{extraction_id}", response_model=ExtractionResponse)
async def get_extraction(
    extraction_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: DataStore = Depends(get_store),
) -> ExtractionResponse:
    """Fetch an AI extraction for review before user confirmation."""
    ext = await store.get_extraction(current_user.user_id, extraction_id)
    if not ext:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Extraction not found.")
    return ExtractionResponse(**ext)


@router.post("/extractions/{extraction_id}/verify")
async def verify_extraction(
    extraction_id: str,
    body: ExtractionVerifyRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: DataStore = Depends(get_store),
) -> dict[str, Any]:
    """Confirm or reject an AI extraction; only verified data feeds timeline and rules."""
    result = await store.verify_or_reject_extraction(
        owner_user_id=current_user.user_id,
        extraction_id=extraction_id,
        action=body.action,
        event_type=body.event_type,
        title=body.title,
        event_date=body.event_date,
        summary_text=body.summary_text,
        verified_json=body.verified_json,
    )
    await record_audit_event(
        store,
        user_id=current_user.user_id,
        action=f"extraction.{body.action}",
        resource_type="extraction",
        resource_id=extraction_id,
    )
    return result


@router.get("/timeline", response_model=PaginatedResponse[TimelineEventResponse])
async def list_timeline(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    verified_only: bool = Query(default=True),
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: DataStore = Depends(get_store),
) -> PaginatedResponse[TimelineEventResponse]:
    """List longitudinal timeline events for the authenticated user."""
    rows, total = await store.list_timeline_events(
        current_user.user_id, limit=limit, offset=offset, verified_only=verified_only
    )
    return PaginatedResponse(
        items=[TimelineEventResponse(**r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/reminders", response_model=ReminderResponse, status_code=status.HTTP_201_CREATED)
async def create_reminder(
    body: ReminderCreateRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: DataStore = Depends(get_store),
) -> ReminderResponse:
    """Create a user-confirmed reminder (blocks linking to unverified AI extractions)."""
    row = await store.create_reminder(
        current_user.user_id,
        {
            "family_member_id": body.family_member_id,
            "source_extraction_id": body.source_extraction_id,
            "title": body.title.strip(),
            "schedule_type": body.schedule_type,
            "due_at": body.due_at.isoformat(),
        },
    )
    return ReminderResponse(**row)


@router.get("/reminders", response_model=PaginatedResponse[ReminderResponse])
async def list_reminders(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: DataStore = Depends(get_store),
) -> PaginatedResponse[ReminderResponse]:
    """List reminders owned by the authenticated user."""
    rows, total = await store.list_reminders(current_user.user_id, limit=limit, offset=offset)
    return PaginatedResponse(
        items=[ReminderResponse(**r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/alerts", response_model=PaginatedResponse[AlertResponse])
async def list_alerts(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: DataStore = Depends(get_store),
) -> PaginatedResponse[AlertResponse]:
    """List deterministic clinical alerts generated from verified records."""
    rows, total = await store.list_alerts(current_user.user_id, limit=limit, offset=offset)
    return PaginatedResponse(
        items=[AlertResponse(**r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/alerts/{alert_id}/acknowledge", response_model=AlertResponse)
async def acknowledge_alert(
    alert_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: DataStore = Depends(get_store),
) -> AlertResponse:
    """Acknowledge a deterministic alert."""
    alert = await store.acknowledge_alert(current_user.user_id, alert_id)
    if not alert:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found.")
    return AlertResponse(**alert)
