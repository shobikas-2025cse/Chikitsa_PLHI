from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field

from backend.dependencies.auth import get_authenticated_user, get_current_user_supabase_client
from backend.services.document_naming import resolve_document_display_name
from backend.services.report_comparison_service import ReportComparisonService
from backend.services.prescription_comparison_service import PrescriptionComparisonService

router = APIRouter(prefix="/comparison", tags=["report comparison"])


class MultiReportComparisonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profile_id: UUID | None = None
    document_ids: list[UUID] = Field(min_length=2, max_length=20)
    tolerance_percent: float = Field(default=0.0, ge=0.0, le=50.0)


@router.post("/multi")
def compare_multiple_documents(
    body: MultiReportComparisonRequest,
    user: Annotated[dict[str, Any], Depends(get_authenticated_user)],
    supabase: Annotated[Any, Depends(get_current_user_supabase_client)],
) -> dict[str, Any]:
    return ReportComparisonService.compare_multiple(
        supabase,
        user["id"],
        body.document_ids,
        profile_id=body.profile_id,
        tolerance_percent=body.tolerance_percent,
    )


@router.get("/prescriptions")
def list_confirmed_prescriptions(
    user: Annotated[dict[str, Any], Depends(get_authenticated_user)],
    supabase: Annotated[Any, Depends(get_current_user_supabase_client)],
    profile_id: Annotated[UUID | None, Query()] = None,
) -> dict[str, Any]:
    prescriptions = PrescriptionComparisonService.list_confirmed(
        supabase,
        user["id"],
        profile_id=profile_id,
    )
    return {"prescriptions": [
        {
            "id": str(document["id"]),
            "file_name": document.get("file_name"),
            "display_name": resolve_document_display_name(
                document,
                profile_name=document.get("profile_name"),
            ),
            "report_date": document.get("report_date"),
            "items": document.get("items", []),
        }
        for document in prescriptions if document.get("items")
    ]}


@router.get("/prescriptions/compare")
def compare_prescriptions(
    previous_document_id: Annotated[UUID, Query()],
    latest_document_id: Annotated[UUID, Query()],
    user: Annotated[dict[str, Any], Depends(get_authenticated_user)],
    supabase: Annotated[Any, Depends(get_current_user_supabase_client)],
) -> dict[str, Any]:
    return PrescriptionComparisonService.compare(
        supabase, user["id"], previous_document_id, latest_document_id,
    )


@router.get("/reports")
def list_eligible_comparison_reports(
    user: Annotated[dict[str, Any], Depends(get_authenticated_user)],
    supabase: Annotated[Any, Depends(get_current_user_supabase_client)],
    from_month: Annotated[str | None, Query()] = None,
    to_month: Annotated[str | None, Query()] = None,
    profile_id: Annotated[UUID | None, Query()] = None,
    document_type: Annotated[str | None, Query()] = None,
) -> dict[str, Any]:
    return ReportComparisonService.list_eligible_reports(
        supabase,
        user["id"],
        from_month=from_month,
        to_month=to_month,
        profile_id=profile_id,
        document_type=document_type,
    )


@router.get("")
def compare_documents(
    previous_document_id: Annotated[UUID, Query()],
    latest_document_id: Annotated[UUID, Query()],
    user: Annotated[dict[str, Any], Depends(get_authenticated_user)],
    supabase: Annotated[Any, Depends(get_current_user_supabase_client)],
) -> dict[str, Any]:
    return ReportComparisonService.compare(
        supabase,
        user["id"],
        previous_document_id,
        latest_document_id,
    )
