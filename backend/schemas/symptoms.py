"""Strict Pydantic schemas for the Symptom & Side-effect Tracking module."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MIN_OCCURRED_AT = datetime(1900, 1, 1, 0, 0, 0, tzinfo=UTC)


def _validate_occurred_at_bounds(value: datetime) -> datetime:
    normalized = value if value.tzinfo is not None else value.replace(tzinfo=UTC)
    if normalized < MIN_OCCURRED_AT:
        raise ValueError("occurred_at cannot be before 1900-01-01")
    if normalized > datetime.now(UTC) + timedelta(minutes=5):
        raise ValueError("occurred_at cannot be more than 5 minutes in the future")
    return normalized


class SymptomCreateRequest(BaseModel):
    """Create payload for a user-reported symptom or possible side effect."""

    model_config = ConfigDict(extra="forbid")

    profile_id: UUID | None = None
    symptom_name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=2000)
    severity: Literal["mild", "moderate", "severe"]
    occurred_at: datetime
    time_known: bool = True
    entry_type: Literal["symptom", "possible_side_effect"] = "symptom"
    related_medication_id: UUID | None = None
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("symptom_name")
    @classmethod
    def trim_and_validate_name(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("symptom_name cannot be blank")
        if len(trimmed) > 100:
            raise ValueError("symptom_name exceeds 100 characters")
        return trimmed

    @field_validator("occurred_at")
    @classmethod
    def check_occurred_at(cls, value: datetime) -> datetime:
        return _validate_occurred_at_bounds(value)

    @model_validator(mode="after")
    def check_side_effect_requires_medication(self) -> SymptomCreateRequest:
        if self.entry_type == "possible_side_effect" and self.related_medication_id is None:
            raise ValueError("possible_side_effect entries require a confirmed related medication")
        return self


class SymptomUpdateRequest(BaseModel):
    """Full/partial update payload; forbids user_id, created_at, and snapshot tampering."""

    model_config = ConfigDict(extra="forbid")

    profile_id: UUID | None = None
    symptom_name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=2000)
    severity: Literal["mild", "moderate", "severe"]
    occurred_at: datetime
    time_known: bool = True
    entry_type: Literal["symptom", "possible_side_effect"] = "symptom"
    related_medication_id: UUID | None = None
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("symptom_name")
    @classmethod
    def trim_and_validate_name(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("symptom_name cannot be blank")
        if len(trimmed) > 100:
            raise ValueError("symptom_name exceeds 100 characters")
        return trimmed

    @field_validator("occurred_at")
    @classmethod
    def check_occurred_at(cls, value: datetime) -> datetime:
        return _validate_occurred_at_bounds(value)

    @model_validator(mode="after")
    def check_side_effect_requires_medication(self) -> SymptomUpdateRequest:
        if self.entry_type == "possible_side_effect" and self.related_medication_id is None:
            raise ValueError("possible_side_effect entries require a confirmed related medication")
        return self


class SafetyNoticeResponse(BaseModel):
    """Neutral safety guidance returned alongside save responses; never stored."""

    level: Literal["none", "urgent", "self_harm"]
    message: str | None = None
    emergency_number: str | None = None


class SymptomLogResponse(BaseModel):
    """Persisted symptom or user-reported possible side effect record."""

    id: str
    profile_id: str | None = None
    symptom_name: str
    description: str | None = None
    severity: Literal["mild", "moderate", "severe"]
    occurred_at: datetime
    time_known: bool
    entry_type: Literal["symptom", "possible_side_effect"]
    related_medication_id: str | None = None
    related_medication_name: str | None = None
    medication_is_active: bool | None = None
    notes: str | None = None
    created_at: datetime
    updated_at: datetime


class SymptomMutationResponse(BaseModel):
    """Response returned on create and update, including neutral safety notice."""

    entry: SymptomLogResponse
    safety_notice: SafetyNoticeResponse


class ConfirmedMedicationOption(BaseModel):
    """Confirmed medication available for optional linking in the symptom form."""

    id: str
    name: str
    event_date: date
    family_member_id: str | None = None


class SeverityCounts(BaseModel):
    """Aggregate counts per severity level."""

    mild: int = Field(ge=0)
    moderate: int = Field(ge=0)
    severe: int = Field(ge=0)


class FrequentSymptomCount(BaseModel):
    """Case-insensitive grouped frequency entry."""

    symptom_name: str
    count: int = Field(ge=1)


class SymptomSummaryResponse(BaseModel):
    """Summary metrics for the symptom tracking dashboard."""

    total_entries: int = Field(ge=0)
    entries_last_30_days: int = Field(ge=0)
    severity_counts: SeverityCounts
    top_symptoms: list[FrequentSymptomCount]
    recent_entries: list[SymptomLogResponse]


class TrendBucket(BaseModel):
    """Single continuous time-series bucket in user's local timezone."""

    bucket_start: date
    total_count: int = Field(ge=0)
    mild_count: int = Field(ge=0)
    moderate_count: int = Field(ge=0)
    severe_count: int = Field(ge=0)


class SymptomTrendsResponse(BaseModel):
    """Trend chart payload with continuous empty/populated buckets."""

    from_date: date
    to_date: date
    bucket: Literal["day", "week", "month"]
    timezone: str
    buckets: list[TrendBucket]


class SymptomOrganiseRequest(BaseModel):
    """Request for optional Gemini draft structuring (saves nothing)."""

    model_config = ConfigDict(extra="forbid")

    free_text: str = Field(min_length=1, max_length=2000)

    @field_validator("free_text")
    @classmethod
    def check_non_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("free_text cannot be blank")
        return value


class SymptomOrganisedDraft(BaseModel):
    """Strict AI-suggested draft schema; user must review and save manually."""

    model_config = ConfigDict(extra="forbid")

    symptom_name: str = Field(min_length=1, max_length=100)
    severity: Literal["mild", "moderate", "severe"] | None = None
    time_context: str | None = Field(default=None, max_length=120)

    @field_validator("symptom_name")
    @classmethod
    def trim_symptom(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("symptom_name cannot be blank")
        return cleaned


class SymptomOrganiseResponse(BaseModel):
    """Response from /api/symptoms/organise (never persisted)."""

    status: Literal["ai_organised_unconfirmed"] = "ai_organised_unconfirmed"
    original_text: str
    drafts: list[SymptomOrganisedDraft]
