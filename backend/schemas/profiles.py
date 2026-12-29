from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

RelationshipType = Literal[
    "self",
    "father",
    "mother",
    "brother",
    "sister",
    "spouse",
    "child",
    "other",
]
SexCategory = Literal["female", "male", "intersex", "unspecified"]
PregnancyStatus = Literal[
    "not_pregnant",
    "pregnant_trimester_1",
    "pregnant_trimester_2",
    "pregnant_trimester_3",
    "postpartum",
    "unknown",
]

MAX_PHOTO_URL_LENGTH = 300_000


def _validate_photo_url(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > MAX_PHOTO_URL_LENGTH:
        raise ValueError("Profile photo exceeds size limit.")
    lowered = cleaned.lower()
    if lowered.startswith(("https://", "http://")):
        return cleaned
    if lowered.startswith(("data:image/jpeg;base64,", "data:image/png;base64,", "data:image/webp;base64,")):
        return cleaned
    raise ValueError("Profile photo must be an HTTP(S) URL or a PNG/JPEG/WebP image.")


class FamilyProfileCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=1, max_length=120)
    relationship: RelationshipType = "self"
    date_of_birth: date | None = None
    sex_category: SexCategory | None = None
    pregnancy_status: PregnancyStatus | None = None
    photo_url: str | None = None
    clinical_notes: str | None = Field(default=None, max_length=500)

    @field_validator("full_name")
    @classmethod
    def clean_full_name(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("Full name must not be blank.")
        return cleaned

    @field_validator("date_of_birth")
    @classmethod
    def check_dob(cls, value: date | None) -> date | None:
        if value is not None and value > date.today():
            raise ValueError("Date of birth cannot be in the future.")
        return value

    @field_validator("photo_url")
    @classmethod
    def check_photo_url(cls, value: str | None) -> str | None:
        return _validate_photo_url(value)

    @field_validator("clinical_notes")
    @classmethod
    def clean_notes(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @model_validator(mode="after")
    def validate_clinical_pregnancy_consistency(self) -> "FamilyProfileCreateRequest":
        if (
            self.pregnancy_status is not None
            and self.pregnancy_status not in {"not_pregnant", "unknown"}
            and self.sex_category == "male"
        ):
            raise ValueError("Pregnancy status is inconsistent with the selected sex category.")
        return self


class FamilyProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    relationship: RelationshipType | None = None
    date_of_birth: date | None = None
    sex_category: SexCategory | None = None
    pregnancy_status: PregnancyStatus | None = None
    photo_url: str | None = None
    clinical_notes: str | None = Field(default=None, max_length=500)
    is_archived: bool | None = None

    @field_validator("full_name")
    @classmethod
    def clean_full_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("Full name must not be blank.")
        return cleaned

    @field_validator("date_of_birth")
    @classmethod
    def check_dob(cls, value: date | None) -> date | None:
        if value is not None and value > date.today():
            raise ValueError("Date of birth cannot be in the future.")
        return value

    @field_validator("photo_url")
    @classmethod
    def check_photo_url(cls, value: str | None) -> str | None:
        return _validate_photo_url(value)

    @field_validator("clinical_notes")
    @classmethod
    def clean_notes(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @model_validator(mode="after")
    def validate_clinical_pregnancy_consistency(self) -> "FamilyProfileUpdateRequest":
        if (
            self.pregnancy_status is not None
            and self.pregnancy_status not in {"not_pregnant", "unknown"}
            and self.sex_category == "male"
        ):
            raise ValueError("Pregnancy status is inconsistent with the selected sex category.")
        return self


class FamilyProfileItem(BaseModel):
    id: str
    user_id: str | None = None
    full_name: str
    relationship: str = "self"
    date_of_birth: date | None = None
    age_years: int | None = None
    sex_category: str | None = None
    pregnancy_status: str | None = None
    photo_url: str | None = None
    clinical_notes: str | None = None
    is_archived: bool = False
    created_at: datetime | str | None = None
    updated_at: datetime | str | None = None
    schema_extended: bool = True


class FamilyProfileListResponse(BaseModel):
    profiles: list[FamilyProfileItem]
    count: int
    active_count: int
    archived_count: int


class FamilyProfileResponse(BaseModel):
    profile: FamilyProfileItem
