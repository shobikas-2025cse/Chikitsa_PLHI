from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from backend.dependencies.auth import get_authenticated_user, get_current_user_supabase_client
from backend.services.health_timeline_service import HealthTimelineService

router = APIRouter(prefix="/records", tags=["records"])


@router.get("")
def list_verified_records(
    user: Annotated[dict[str, Any], Depends(get_authenticated_user)],
    supabase: Annotated[Any, Depends(get_current_user_supabase_client)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    profile_id: Annotated[UUID | None, Query()] = None,
) -> dict[str, Any]:
    records, total = HealthTimelineService.get_verified_records(
        supabase, user["id"], limit=limit, offset=offset, profile_id=profile_id
    )
    return {
        "records": records,
        "count": len(records),
        "pagination": {
            "limit": limit,
            "offset": offset,
            "total": total,
            "has_more": offset + len(records) < total,
        },
    }
