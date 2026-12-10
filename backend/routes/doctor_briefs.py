"""FastAPI endpoints for AI Doctor Brief generation, review/approval, and PDF export."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from backend.config import Settings, get_settings
from backend.dependencies import get_store
from backend.schemas.common import PaginatedResponse
from backend.schemas.doctor_briefs import (
    DoctorBriefApproveRequest,
    DoctorBriefDashboardStats,
    DoctorBriefGenerateRequest,
    DoctorBriefResponse,
)
from backend.security import AuthenticatedUser, get_current_user, rate_limiter
from backend.services.audit import record_audit_event
from backend.services.doctor_brief_agent import DoctorBriefAgentService
from backend.services.doctor_brief_pdf import render_doctor_brief_pdf
from backend.services.gemini_service import AIServiceUnavailableError
from backend.services.store import DataStore

router = APIRouter(prefix="/api/doctor-briefs", tags=["doctor-briefs"])


def _get_agent_service(
    settings: Settings = Depends(get_settings),
    store: DataStore = Depends(get_store),
) -> DoctorBriefAgentService:
    return DoctorBriefAgentService(store=store, settings=settings)


@router.get("/dashboard", response_model=DoctorBriefDashboardStats)
async def get_brief_dashboard(
    profile_id: UUID | None = Query(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: DataStore = Depends(get_store),
) -> DoctorBriefDashboardStats:
    """Return count of patient's stored records and previously generated briefs."""
    records = await store.fetch_patient_longitudinal_records(
        current_user.user_id, str(profile_id) if profile_id else None
    )
    available_count = sum(
        len(records.get(k, []))
        for k in ("documents", "extractions", "timeline_events", "symptom_logs", "reminders", "alerts")
    )
    rows, _ = await store.list_doctor_briefs(current_user.user_id, limit=20, offset=0)
    latest = DoctorBriefResponse(**rows[0]) if rows else None
    briefs_summary = [
        {
            "id": r["id"],
            "version": r["version"],
            "status": r["status"],
            "records_analysed": r["records_analysed"],
            "covered_period_start": r.get("covered_period_start"),
            "covered_period_end": r.get("covered_period_end"),
            "generated_at": r["generated_at"],
            "approved_at": r.get("approved_at"),
        }
        for r in rows
    ]
    return DoctorBriefDashboardStats(
        available_records_count=available_count,
        latest_brief=latest,
        briefs=briefs_summary,
    )


@router.post("/generate", response_model=DoctorBriefResponse, status_code=status.HTTP_201_CREATED)
async def generate_doctor_brief(
    body: DoctorBriefGenerateRequest | None = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    store: DataStore = Depends(get_store),
    agent: DoctorBriefAgentService = Depends(_get_agent_service),
) -> DoctorBriefResponse:
    """Retrieve patient longitudinal records and run controlled Gemini synthesis."""
    rate_limiter.check(
        f"doctor_brief_gen:{current_user.user_id}",
        limit=settings.rate_limit_brief_generate_per_minute,
        window_seconds=60,
    )
    await store.check_and_increment_ai_quota(current_user.user_id, settings.daily_ai_quota_per_user)

    try:
        brief = await agent.generate_brief(
            user_id=current_user.user_id,
            profile_id=body.profile_id if body else None,
        )
    except AIServiceUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=exc.user_message,
        ) from exc

    await record_audit_event(
        store,
        user_id=current_user.user_id,
        action="doctor_brief.generate",
        resource_type="doctor_brief",
        resource_id=brief.id,
        metadata={"version": brief.version, "status": brief.status, "records_analysed": brief.records_analysed},
    )
    return brief


@router.get("", response_model=PaginatedResponse[DoctorBriefResponse])
async def list_doctor_briefs(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: DataStore = Depends(get_store),
) -> PaginatedResponse[DoctorBriefResponse]:
    """List versioned Doctor Briefs owned strictly by the authenticated patient."""
    rows, total = await store.list_doctor_briefs(current_user.user_id, limit=limit, offset=offset)
    return PaginatedResponse(
        items=[DoctorBriefResponse(**r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{brief_id}", response_model=DoctorBriefResponse)
async def get_doctor_brief(
    brief_id: UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: DataStore = Depends(get_store),
) -> DoctorBriefResponse:
    """Fetch a single Doctor Brief version owned by the authenticated patient."""
    row = await store.get_doctor_brief(current_user.user_id, str(brief_id))
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Doctor Brief not found.")
    return DoctorBriefResponse(**row)


@router.post("/{brief_id}/approve", response_model=DoctorBriefResponse)
async def approve_doctor_brief(
    brief_id: UUID,
    body: DoctorBriefApproveRequest | None = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: DataStore = Depends(get_store),
) -> DoctorBriefResponse:
    """Record patient review/approval and optional consultation notes before PDF export."""
    row = await store.approve_doctor_brief(
        current_user.user_id,
        str(brief_id),
        body.patient_consultation_notes if body else None,
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Doctor Brief not found.")
    await record_audit_event(
        store,
        user_id=current_user.user_id,
        action="doctor_brief.approve",
        resource_type="doctor_brief",
        resource_id=str(brief_id),
    )
    return DoctorBriefResponse(**row)


@router.get("/{brief_id}/export")
async def export_doctor_brief_pdf(
    brief_id: UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: DataStore = Depends(get_store),
) -> Response:
    """Export an approved Doctor Brief as a multi-page PDF document."""
    row = await store.get_doctor_brief(current_user.user_id, str(brief_id))
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Doctor Brief not found.")
    brief = DoctorBriefResponse(**row)
    if brief.status != "approved":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Please review and approve the Doctor Brief before downloading as PDF.",
        )

    pdf_bytes = render_doctor_brief_pdf(brief)
    await record_audit_event(
        store,
        user_id=current_user.user_id,
        action="doctor_brief.export_pdf",
        resource_type="doctor_brief",
        resource_id=str(brief_id),
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="chikitsa-doctor-brief-v{brief.version}.pdf"',
            "Cache-Control": "no-store",
        },
    )
