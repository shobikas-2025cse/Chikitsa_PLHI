"""Permissioned doctor-summary sharing routes with hashed tokens and instant revocation."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from backend.config import Settings, get_settings
from backend.dependencies import get_store
from backend.schemas.common import PaginatedResponse
from backend.schemas.documents import (
    SharedSummaryPublicResponse,
    ShareLinkCreateRequest,
    ShareLinkResponse,
    TimelineEventResponse,
)
from backend.security import AuthenticatedUser, client_ip_key, get_current_user, rate_limiter
from backend.services.audit import record_audit_event
from backend.services.store import DataStore

router = APIRouter(prefix="/api/v1/shares", tags=["sharing"])

MEDICAL_DISCLAIMER = (
    "Chikitsa organises user-verified health records for informational convenience only. "
    "It does not diagnose, prescribe, or replace professional medical advice."
)


@router.post("", response_model=ShareLinkResponse, status_code=status.HTTP_201_CREATED)
async def create_share_link(
    body: ShareLinkCreateRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: DataStore = Depends(get_store),
) -> ShareLinkResponse:
    """Create a time-bounded share link over verified timeline events only."""
    link = await store.create_share_link(
        owner_user_id=current_user.user_id,
        family_member_id=body.family_member_id,
        scope=body.scope,
        included_event_ids=body.included_event_ids,
        expires_in_hours=body.expires_in_hours,
    )
    await record_audit_event(
        store,
        user_id=current_user.user_id,
        action="share_link.create",
        resource_type="share_link",
        resource_id=link["id"],
        metadata={"scope": body.scope, "expires_in_hours": body.expires_in_hours},
    )
    return ShareLinkResponse(**link)


@router.get("", response_model=PaginatedResponse[ShareLinkResponse])
async def list_share_links(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: DataStore = Depends(get_store),
) -> PaginatedResponse[ShareLinkResponse]:
    """List share links owned by the authenticated user."""
    rows, total = await store.list_share_links(current_user.user_id, limit=limit, offset=offset)
    return PaginatedResponse(
        items=[ShareLinkResponse(**{k: v for k, v in r.items() if k != "token_hash"}) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/{share_id}/revoke", response_model=ShareLinkResponse)
async def revoke_share_link(
    share_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    store: DataStore = Depends(get_store),
) -> ShareLinkResponse:
    """Immediately revoke an active share link."""
    link = await store.revoke_share_link(current_user.user_id, share_id)
    if not link:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Share link not found.")
    await record_audit_event(
        store,
        user_id=current_user.user_id,
        action="share_link.revoke",
        resource_type="share_link",
        resource_id=share_id,
    )
    return ShareLinkResponse(**{k: v for k, v in link.items() if k != "token_hash"})


@router.get("/public/{raw_token}", response_model=SharedSummaryPublicResponse)
async def view_shared_summary(
    raw_token: str,
    request: Request,
    settings: Settings = Depends(get_settings),
    store: DataStore = Depends(get_store),
) -> SharedSummaryPublicResponse:
    """Read-only doctor summary endpoint validated via hashed token, expiry, and revocation."""
    rate_limiter.check(
        f"share_public:{client_ip_key(request)}",
        limit=settings.rate_limit_auth_per_minute,
        window_seconds=60,
    )
    result = await store.get_public_share_summary(raw_token)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Share link is invalid, expired, or revoked.",
        )
    link = result["link"]
    await record_audit_event(
        store,
        user_id=link["owner_user_id"],
        action="share_link.access",
        resource_type="share_link",
        resource_id=link["id"],
    )
    return SharedSummaryPublicResponse(
        scope=link["scope"],
        expires_at=link["expires_at"],
        medical_disclaimer=MEDICAL_DISCLAIMER,
        events=[TimelineEventResponse(**e) for e in result["events"]],
    )
