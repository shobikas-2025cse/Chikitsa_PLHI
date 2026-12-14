from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from backend.dependencies.auth import get_authenticated_user, get_current_user_supabase_client
from backend.services.document_naming import resolve_document_display_name
from backend.services.report_comparison_service import ReportComparisonService
from backend.services.prescription_comparison_service import PrescriptionComparisonService

router = APIRouter(prefix="/comparison", tags=["report comparison"])


@router.get("/prescriptions")
def list_confirmed_prescriptions(
    user: Annotated[dict[str, Any], Depends(get_authenticated_user)],
    supabase: Annotated[Any, Depends(get_current_user_supabase_client)],
) -> dict[str, Any]:
    prescriptions = PrescriptionComparisonService.list_confirmed(supabase, user["id"])
    return {"prescriptions": [
        {
            "id": str(document["id"]),
            "file_name": document.get("file_name"),
            "display_name": resolve_document_display_name(document),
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
