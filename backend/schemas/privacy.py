"""Schemas for India DPDP Act 2023 consent, export, withdrawal, and deletion."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ConsentGrantRequest(BaseModel):
    """Versioned consent record submitted at signup or before first upload."""

    consent_type: Literal["signup", "document_upload", "ai_processing", "caregiver_share"]
    consent_version: str = Field(min_length=1, max_length=64)
    privacy_policy_version: str = Field(min_length=1, max_length=64)
    terms_version: str = Field(min_length=1, max_length=64)
    granted: bool
    purpose: str = Field(min_length=5, max_length=500)
    ai_provider_disclosed: bool = False


class ConsentRecordResponse(BaseModel):
    """Persisted versioned consent entry."""

    id: str
    consent_type: Literal["signup", "document_upload", "ai_processing", "caregiver_share"]
    consent_version: str
    privacy_policy_version: str
    terms_version: str
    granted: bool
    purpose: str
    ai_provider_disclosed: bool
    granted_at: datetime
    withdrawn_at: datetime | None = None


class WithdrawConsentRequest(BaseModel):
    """Withdraw a previously granted consent category."""

    consent_type: Literal["signup", "document_upload", "ai_processing", "caregiver_share"]


class DataExportResponse(BaseModel):
    """Full DPDP data subject export payload."""

    exported_at: datetime
    data_region: str
    profile: dict[str, Any] | None = None
    family_members: list[dict[str, Any]]
    consent_records: list[dict[str, Any]]
    documents: list[dict[str, Any]]
    extractions: list[dict[str, Any]]
    timeline_events: list[dict[str, Any]]
    reminders: list[dict[str, Any]]
    alerts: list[dict[str, Any]]
    share_links: list[dict[str, Any]]
    symptom_logs: list[dict[str, Any]] = Field(default_factory=list)
    doctor_briefs: list[dict[str, Any]] = Field(default_factory=list)
    hospital_locations: list[dict[str, Any]] = Field(default_factory=list)
    location_reminder_settings: dict[str, Any] | None = None
    location_notification_events: list[dict[str, Any]] = Field(default_factory=list)


class AccountDeleteRequest(BaseModel):
    """Explicit confirmation required before irreversible account deletion."""

    confirm_phrase: Literal["DELETE MY ACCOUNT"]


class AccountDeleteResponse(BaseModel):
    """Summary of deleted records and storage objects."""

    deleted: bool
    storage_objects_removed: int
    records_removed: dict[str, int]
