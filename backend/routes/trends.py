from datetime import date
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.dependencies.auth import get_authenticated_user, get_current_user_supabase_client
from backend.services.health_trends_service import HealthTrendsService

router = APIRouter(prefix="/trends", tags=["health trends"])


@router.get("")
def get_health_trend(
    user: Annotated[dict[str, Any], Depends(get_authenticated_user)],
    supabase: Annotated[Any, Depends(get_current_user_supabase_client)],
    test_name: Annotated[str, Query(min_length=1, max_length=200)],
    start_date: Annotated[date | None, Query()] = None,
    end_date: Annotated[date | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    profile_id: Annotated[UUID | None, Query()] = None,
) -> dict[str, Any]:
    if not test_name.strip():
        raise HTTPException(status_code=422, detail="test_name must not be blank")
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=422, detail="start_date must be on or before end_date")
    return HealthTrendsService.get_trend(
        supabase,
        user["id"],
        test_name,
        start_date=start_date,
        end_date=end_date,
        limit=limit,
        offset=offset,
        profile_id=profile_id,
    )
