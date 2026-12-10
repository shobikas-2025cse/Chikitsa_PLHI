"""Authentication mode discovery and local-development-only session issuer."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from backend.config import Settings, get_settings
from backend.security import get_local_dev_jwt_secret

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


class AuthModeResponse(BaseModel):
    mode: str
    supabase_configured: bool


class LocalDevSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(default="patient@chikitsa.local", min_length=3, max_length=160)


class LocalDevSessionResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    email: str
    expires_in: int


@router.get("/mode", response_model=AuthModeResponse)
async def get_auth_mode(settings: Settings = Depends(get_settings)) -> AuthModeResponse:
    """Tell the frontend whether cloud Supabase Auth is configured or local dev sandbox applies."""
    is_local_dev = get_local_dev_jwt_secret(settings) is not None
    return AuthModeResponse(
        mode="local_dev" if is_local_dev else "supabase",
        supabase_configured=bool(settings.supabase_url.strip()),
    )


@router.post("/local-session", response_model=LocalDevSessionResponse)
async def create_local_dev_session(
    body: LocalDevSessionRequest | None = None,
    settings: Settings = Depends(get_settings),
) -> LocalDevSessionResponse:
    """Mint a real signed HS256 JWT ONLY in unconfigured local development (404 elsewhere)."""
    dev_secret = get_local_dev_jwt_secret(settings)
    if dev_secret is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Local development session endpoint is disabled in this environment.",
        )

    email = (body.email if body else "patient@chikitsa.local").strip().lower()
    if "@" not in email:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Please enter a valid email address.",
        )

    user_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"chikitsa-local:{email}"))
    now = datetime.now(UTC)
    ttl_seconds = 8 * 3600
    token = jwt.encode(
        {
            "sub": user_id,
            "email": email,
            "aud": "authenticated",
            "role": "authenticated",
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(seconds=ttl_seconds)).timestamp()),
        },
        dev_secret,
        algorithm="HS256",
    )
    return LocalDevSessionResponse(
        access_token=token,
        user_id=user_id,
        email=email,
        expires_in=ttl_seconds,
    )
