"""Shared response schemas for health, pagination, errors, and jobs."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ErrorResponse(BaseModel):
    """Sanitized API error response (never exposes stack traces or internals)."""

    error: str
    detail: str
    request_id: str | None = None


class HealthResponse(BaseModel):
    """Liveness and readiness check payload."""

    status: Literal["ok", "degraded"]
    environment: str
    region: str
    gemini_paid_tier_confirmed: bool


class JobStatusResponse(BaseModel):
    """Background processing job state."""

    id: str
    job_type: str
    resource_id: str | None = None
    status: Literal["queued", "running", "succeeded", "failed"]
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class PaginatedResponse[T](BaseModel):
    """Standard paginated collection wrapper."""

    items: list[T]
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)
