from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from backend.dependencies.auth import get_authenticated_user, get_current_user_supabase_client
from backend.services.dashboard_service import DashboardService

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary")
def get_dashboard_summary(
    user: Annotated[dict[str, Any], Depends(get_authenticated_user)],
    supabase: Annotated[Any, Depends(get_current_user_supabase_client)],
    recent_limit: Annotated[int, Query(ge=1, le=50)] = 10,
    profile_id: Annotated[UUID | None, Query()] = None,
) -> dict[str, Any]:
    return DashboardService.get_summary(
        supabase,
        user["id"],
        recent_limit=recent_limit,
        profile_id=profile_id,
    )
