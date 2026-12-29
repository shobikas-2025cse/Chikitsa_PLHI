from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from backend.dependencies.auth import get_authenticated_user, get_current_user_supabase_client
from backend.schemas.profiles import (
    FamilyProfileCreateRequest,
    FamilyProfileListResponse,
    FamilyProfileResponse,
    FamilyProfileUpdateRequest,
)
from backend.services.health_profile_service import HealthProfileService

router = APIRouter(prefix="/profiles", tags=["family profiles"])


@router.get("", response_model=FamilyProfileListResponse)
def list_family_profiles(
    user: Annotated[dict[str, Any], Depends(get_authenticated_user)],
    supabase: Annotated[Any, Depends(get_current_user_supabase_client)],
    include_archived: Annotated[bool, Query()] = False,
) -> dict[str, Any]:
    return HealthProfileService.list_profiles(
        supabase,
        user["id"],
        include_archived=include_archived,
    )


@router.post("", response_model=FamilyProfileResponse, status_code=status.HTTP_201_CREATED)
def create_family_profile(
    body: FamilyProfileCreateRequest,
    user: Annotated[dict[str, Any], Depends(get_authenticated_user)],
    supabase: Annotated[Any, Depends(get_current_user_supabase_client)],
) -> dict[str, Any]:
    profile = HealthProfileService.create_profile(supabase, user["id"], body)
    return {"profile": profile}


@router.get("/{profile_id}", response_model=FamilyProfileResponse)
def get_family_profile(
    profile_id: UUID,
    user: Annotated[dict[str, Any], Depends(get_authenticated_user)],
    supabase: Annotated[Any, Depends(get_current_user_supabase_client)],
) -> dict[str, Any]:
    profile = HealthProfileService.get_owned_profile(supabase, user["id"], profile_id)
    return {"profile": profile}


@router.patch("/{profile_id}", response_model=FamilyProfileResponse)
def update_family_profile(
    profile_id: UUID,
    body: FamilyProfileUpdateRequest,
    user: Annotated[dict[str, Any], Depends(get_authenticated_user)],
    supabase: Annotated[Any, Depends(get_current_user_supabase_client)],
) -> dict[str, Any]:
    profile = HealthProfileService.update_profile(supabase, user["id"], profile_id, body)
    return {"profile": profile}


@router.post("/{profile_id}/archive", response_model=FamilyProfileResponse)
def archive_family_profile(
    profile_id: UUID,
    user: Annotated[dict[str, Any], Depends(get_authenticated_user)],
    supabase: Annotated[Any, Depends(get_current_user_supabase_client)],
) -> dict[str, Any]:
    profile = HealthProfileService.update_profile(
        supabase,
        user["id"],
        profile_id,
        FamilyProfileUpdateRequest(is_archived=True),
    )
    return {"profile": profile}


@router.post("/{profile_id}/restore", response_model=FamilyProfileResponse)
def restore_family_profile(
    profile_id: UUID,
    user: Annotated[dict[str, Any], Depends(get_authenticated_user)],
    supabase: Annotated[Any, Depends(get_current_user_supabase_client)],
) -> dict[str, Any]:
    profile = HealthProfileService.update_profile(
        supabase,
        user["id"],
        profile_id,
        FamilyProfileUpdateRequest(is_archived=False),
    )
    return {"profile": profile}
