"""Liveness and readiness health-check endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status

from backend.config import Settings, get_settings
from backend.dependencies import get_store
from backend.schemas.common import HealthResponse
from backend.services.store import DataStore

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def liveness(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Lightweight liveness check for Cloud Run and uptime monitors."""
    return HealthResponse(
        status="ok",
        environment=settings.app_env,
        region=settings.environment_region,
        gemini_paid_tier_confirmed=settings.gemini_paid_tier_confirmed,
    )


@router.get("/ready", response_model=HealthResponse)
async def readiness(
    response: Response,
    settings: Settings = Depends(get_settings),
    store: DataStore = Depends(get_store),
) -> HealthResponse:
    """Readiness probe verifying database connectivity."""
    healthy = await store.ping()
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(
        status="ok" if healthy else "degraded",
        environment=settings.app_env,
        region=settings.environment_region,
        gemini_paid_tier_confirmed=settings.gemini_paid_tier_confirmed,
    )
