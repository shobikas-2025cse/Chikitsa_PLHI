from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from backend.dependencies.auth import get_authenticated_user, get_current_user_supabase_client
from backend.services.report_comparison_service import ReportComparisonService

router = APIRouter(prefix="/comparison", tags=["report comparison"])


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
