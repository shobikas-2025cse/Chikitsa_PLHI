"""FastAPI routes for Symptom & Side-effect Tracking under /api/symptoms."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from backend.config import Settings, get_settings
from backend.dependencies import get_store
from backend.schemas.common import PaginatedResponse
from backend.schemas.symptoms import (
    ConfirmedMedicationOption,
    SymptomCreateRequest,
    SymptomLogResponse,
    SymptomMutationResponse,
    SymptomOrganiseRequest,
    SymptomOrganiseResponse,
    SymptomSummaryResponse,
    SymptomTrendsResponse,
    SymptomUpdateRequest,
)
from backend.security import AuthenticatedUser, get_current_user, rate_limiter
from backend.services.audit import record_audit_event
from backend.services.store import DataStore
from backend.services.symptoms_service import SymptomsService

router = APIRouter(prefix="/api/symptoms", tags=["symptoms"])


def _get_service(
    settings: Settings = Depends(get_settings),
    store: DataStore = Depends(get_store),
) -> SymptomsService:
    return SymptomsService(store=store, settings=settings)


@router.get("/medications", response_model=list[ConfirmedMedicationOption])
async def list_confirmed_medications(
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: SymptomsService = Depends(_get_service),
) -> list[ConfirmedMedicationOption]:
    """Return strictly the user's confirmed medications for optional symptom linking."""
    rows = await service.list_confirmed_medications(current_user.user_id)
    return [ConfirmedMedicationOption(**r) for r in rows]


@router.get("/summary", response_model=SymptomSummaryResponse)
async def get_symptom_summary(
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: SymptomsService = Depends(_get_service),
) -> SymptomSummaryResponse:
    """Return user's aggregate symptom metrics and 5 most recent entries."""
    return await service.get_summary(current_user.user_id)


@router.get("/trends", response_model=SymptomTrendsResponse)
async def get_symptom_trends(
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    bucket: Literal["day", "week", "month"] = Query(default="week"),
    timezone: str | None = Query(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: SymptomsService = Depends(_get_service),
) -> SymptomTrendsResponse:
    """Return continuous timezone-aware bucket counts and severity breakdown."""
    return await service.get_trends(
        current_user.user_id,
        from_date=from_date,
        to_date=to_date,
        bucket=bucket,
        timezone_name=timezone,
    )


@router.post("/organise", response_model=SymptomOrganiseResponse)
async def organise_symptom_notes(
    body: SymptomOrganiseRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    service: SymptomsService = Depends(_get_service),
) -> SymptomOrganiseResponse:
    """Optional Gemini draft helper behind feature flag; saves nothing."""
    rate_limiter.check(
        f"symptoms_organise:{current_user.user_id}",
        limit=settings.rate_limit_symptoms_write_per_minute,
        window_seconds=60,
    )
    return await service.organise_free_text(free_text=body.free_text)


@router.post("", response_model=SymptomMutationResponse, status_code=status.HTTP_201_CREATED)
async def create_symptom(
    body: SymptomCreateRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    store: DataStore = Depends(get_store),
    service: SymptomsService = Depends(_get_service),
) -> SymptomMutationResponse:
    """Create a user-reported symptom or possible side-effect log."""
    rate_limiter.check(
        f"symptoms_write:{current_user.user_id}",
        limit=settings.rate_limit_symptoms_write_per_minute,
        window_seconds=60,
    )
    result = await service.create_entry(current_user.user_id, body)
    await record_audit_event(
        store,
        user_id=current_user.user_id,
        action="symptom.create",
        resource_type="symptom_log",
        resource_id=result.entry.id,
        metadata={"entry_type": result.entry.entry_type},
    )
    return result


@router.get("", response_model=PaginatedResponse[SymptomLogResponse])
async def list_symptoms(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    severity: Literal["mild", "moderate", "severe"] | None = Query(default=None),
    entry_type: Literal["symptom", "possible_side_effect"] | None = Query(default=None),
    medication_id: UUID | None = Query(default=None),
    from_dt: datetime | None = Query(default=None, alias="from"),
    to_dt: datetime | None = Query(default=None, alias="to"),
    q: str | None = Query(default=None, max_length=100),
    profile_id: UUID | None = Query(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: SymptomsService = Depends(_get_service),
) -> PaginatedResponse[SymptomLogResponse]:
    """List symptom entries owned by the authenticated user with filters and stable paging."""
    items, total = await service.list_entries(
        current_user.user_id,
        limit=limit,
        offset=offset,
        severity=severity,
        entry_type=entry_type,
        medication_id=medication_id,
        from_dt=from_dt,
        to_dt=to_dt,
        q=q,
        profile_id=profile_id,
    )
    return PaginatedResponse(items=items, total=total, limit=limit, offset=offset)


@router.get("/{symptom_id}", response_model=SymptomLogResponse)
async def get_symptom(
    symptom_id: UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    service: SymptomsService = Depends(_get_service),
) -> SymptomLogResponse:
    """Fetch a single symptom entry owned by the authenticated user."""
    return await service.get_entry(current_user.user_id, symptom_id)


@router.put("/{symptom_id}", response_model=SymptomMutationResponse)
async def update_symptom(
    symptom_id: UUID,
    body: SymptomUpdateRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    store: DataStore = Depends(get_store),
    service: SymptomsService = Depends(_get_service),
) -> SymptomMutationResponse:
    """Update an existing symptom entry (cannot alter user_id or created_at)."""
    rate_limiter.check(
        f"symptoms_write:{current_user.user_id}",
        limit=settings.rate_limit_symptoms_write_per_minute,
        window_seconds=60,
    )
    result = await service.update_entry(current_user.user_id, symptom_id, body)
    await record_audit_event(
        store,
        user_id=current_user.user_id,
        action="symptom.update",
        resource_type="symptom_log",
        resource_id=str(symptom_id),
    )
    return result


@router.delete("/{symptom_id}")
async def delete_symptom(
    symptom_id: UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    store: DataStore = Depends(get_store),
    service: SymptomsService = Depends(_get_service),
) -> dict[str, bool]:
    """Delete a symptom entry owned by the authenticated user."""
    rate_limiter.check(
        f"symptoms_write:{current_user.user_id}",
        limit=settings.rate_limit_symptoms_write_per_minute,
        window_seconds=60,
    )
    await service.delete_entry(current_user.user_id, symptom_id)
    await record_audit_event(
        store,
        user_id=current_user.user_id,
        action="symptom.delete",
        resource_type="symptom_log",
        resource_id=str(symptom_id),
    )
    return {"deleted": True}
