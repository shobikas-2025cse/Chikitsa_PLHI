"""Schemas for documents, extractions, timeline events, reminders, alerts, and sharing."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class DocumentResponse(BaseModel):
    """Metadata for an uploaded health document."""

    id: str
    family_member_id: str | None = None
    document_type: Literal["prescription", "lab_report", "bill", "discharge_summary", "other"]
    original_filename_sanitized: str
    mime_type: Literal["image/jpeg", "image/png", "application/pdf"]
    byte_size: int
    extraction_status: Literal[
        "pending", "processing", "awaiting_verification", "verified", "failed", "rejected"
    ]
    created_at: datetime


class DocumentUploadResponse(BaseModel):
    """Response returned immediately when upload succeeds and AI job is queued."""

    document: DocumentResponse
    job_id: str
    message: str


class SignedUrlResponse(BaseModel):
    """Short-lived signed download URL for private storage."""

    document_id: str
    signed_url: str
    expires_in_seconds: int


class ExtractionResponse(BaseModel):
    """AI extraction record (must be verified before timeline/alert/share use)."""

    id: str
    document_id: str
    model_name: str
    raw_extracted_json: dict[str, Any]
    verified_json: dict[str, Any] | None = None
    verification_status: Literal["unverified", "verified", "rejected"]
    verified_at: datetime | None = None
    error_code: str | None = None
    created_at: datetime


class ExtractionVerifyRequest(BaseModel):
    """Explicit user verification or rejection of AI-extracted health data."""

    action: Literal["verify", "reject"]
    event_type: Literal["consultation", "lab", "medication", "billing", "note"] = "lab"
    title: str = Field(min_length=1, max_length=200)
    event_date: date
    summary_text: str | None = Field(default=None, max_length=2000)
    verified_json: dict[str, Any] = Field(default_factory=dict)

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("title cannot be blank")
        return cleaned


class TimelineEventResponse(BaseModel):
    """Longitudinal health timeline entry."""

    id: str
    family_member_id: str | None = None
    source_document_id: str | None = None
    source_extraction_id: str | None = None
    event_type: Literal["consultation", "lab", "medication", "billing", "note"]
    title: str
    event_date: date
    summary_text: str | None = None
    metadata: dict[str, Any]
    is_verified: bool
    created_at: datetime


class ReminderCreateRequest(BaseModel):
    """Create a user-confirmed reminder (rejects unverified extraction links)."""

    family_member_id: str | None = None
    source_extraction_id: str | None = None
    title: str = Field(min_length=1, max_length=200)
    schedule_type: Literal["once", "daily", "weekly", "monthly"]
    due_at: datetime


class ReminderResponse(BaseModel):
    """Reminder record."""

    id: str
    family_member_id: str | None = None
    source_extraction_id: str | None = None
    title: str
    schedule_type: Literal["once", "daily", "weekly", "monthly"]
    due_at: datetime
    status: Literal["active", "completed", "paused", "cancelled"]
    created_at: datetime


class AlertResponse(BaseModel):
    """Deterministic clinical alert generated only from verified timeline events."""

    id: str
    timeline_event_id: str
    rule_code: str
    severity: Literal["info", "warning", "critical"]
    message: str
    acknowledged: bool
    created_at: datetime


class ShareLinkCreateRequest(BaseModel):
    """Create a revocable, time-bounded doctor summary share link."""

    family_member_id: str | None = None
    scope: Literal["doctor_summary", "selected_events"] = "doctor_summary"
    included_event_ids: list[str] = Field(default_factory=list, max_length=100)
    expires_in_hours: int = Field(default=24, ge=1, le=168)


class ShareLinkResponse(BaseModel):
    """Share link metadata (raw share token is returned ONLY at creation time)."""

    id: str
    scope: Literal["doctor_summary", "selected_events"]
    included_event_ids: list[str]
    expires_at: datetime
    revoked_at: datetime | None = None
    access_count: int
    created_at: datetime
    share_token: str | None = None


class SharedSummaryPublicResponse(BaseModel):
    """Doctor-facing read-only summary containing strictly verified events."""

    scope: str
    expires_at: datetime
    medical_disclaimer: str
    events: list[TimelineEventResponse]
