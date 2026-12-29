"""Family health profile management with strict user ownership isolation."""

from __future__ import annotations

from datetime import date
from typing import Any, Callable
from uuid import UUID

from fastapi import HTTPException

from backend.schemas.profiles import (
    FamilyProfileCreateRequest,
    FamilyProfileItem,
    FamilyProfileUpdateRequest,
)
from backend.services.health_timeline_service import _fetch_all_pages

_EXTENDED_PROFILE_SELECT = (
    "id, user_id, full_name, relationship, date_of_birth, sex_category, "
    "pregnancy_status, photo_url, clinical_notes, is_archived, created_at, updated_at"
)
_MINIMAL_PROFILE_SELECT = "id, user_id, full_name, created_at"


def calculate_age_years(dob: date | str | None, *, as_of: date | None = None) -> int | None:
    """Compute completed integer years from date_of_birth without storing mutable age."""
    if dob is None:
        return None
    if isinstance(dob, str):
        raw = dob.strip()[:10]
        if not raw:
            return None
        try:
            parsed_dob = date.fromisoformat(raw)
        except ValueError:
            return None
    else:
        parsed_dob = dob

    ref = as_of or date.today()
    if parsed_dob > ref:
        return None
    years = ref.year - parsed_dob.year - ((ref.month, ref.day) < (parsed_dob.month, parsed_dob.day))
    return max(0, years)


def _is_missing_extended_column_error(exc: Exception) -> bool:
    message = str(exc).lower()
    if "42703" in message or "pgrst204" in message:
        return True
    return any(
        col in message
        for col in (
            "relationship",
            "date_of_birth",
            "sex_category",
            "pregnancy_status",
            "photo_url",
            "clinical_notes",
            "is_archived",
            "updated_at",
        )
    ) and ("does not exist" in message or "could not find" in message or "schema cache" in message)


def _with_profile_schema_fallback(
    extended_fn: Callable[[], Any],
    minimal_fn: Callable[[], Any],
) -> tuple[Any, bool]:
    try:
        return extended_fn(), True
    except Exception as exc:
        if not _is_missing_extended_column_error(exc):
            raise
        return minimal_fn(), False


def _serialize_profile(row: dict[str, Any], *, schema_extended: bool = True) -> FamilyProfileItem:
    raw_dob = row.get("date_of_birth")
    parsed_dob: date | None = None
    if isinstance(raw_dob, date):
        parsed_dob = raw_dob
    elif isinstance(raw_dob, str) and raw_dob.strip():
        try:
            parsed_dob = date.fromisoformat(raw_dob.strip()[:10])
        except ValueError:
            parsed_dob = None

    return FamilyProfileItem(
        id=str(row["id"]),
        user_id=str(row["user_id"]) if row.get("user_id") is not None else None,
        full_name=str(row.get("full_name") or "").strip() or "Unnamed Profile",
        relationship=str(row.get("relationship") or "self").strip() or "self",
        date_of_birth=parsed_dob,
        age_years=calculate_age_years(parsed_dob),
        sex_category=row.get("sex_category"),
        pregnancy_status=row.get("pregnancy_status"),
        photo_url=row.get("photo_url"),
        clinical_notes=row.get("clinical_notes"),
        is_archived=bool(row.get("is_archived", False)),
        created_at=row.get("created_at"),
        updated_at=row.get("updated_at"),
        schema_extended=schema_extended,
    )


class HealthProfileService:
    """CRUD and ownership enforcement for family health profiles."""

    @staticmethod
    def list_profiles(
        supabase: Any,
        user_id: str,
        *,
        include_archived: bool = False,
    ) -> dict[str, Any]:
        try:
            rows, schema_extended = _with_profile_schema_fallback(
                lambda: _fetch_all_pages(
                    lambda: supabase.table("health_profiles")
                    .select(_EXTENDED_PROFILE_SELECT, count="exact")
                    .eq("user_id", user_id)
                ),
                lambda: _fetch_all_pages(
                    lambda: supabase.table("health_profiles")
                    .select(_MINIMAL_PROFILE_SELECT, count="exact")
                    .eq("user_id", user_id)
                ),
            )
        except Exception as exc:
            raise HTTPException(status_code=502, detail="Unable to retrieve family health profiles") from exc

        items = [
            _serialize_profile(row, schema_extended=schema_extended)
            for row in rows
            if row.get("id") is not None and str(row.get("user_id") or user_id) == user_id
        ]
        items.sort(
            key=lambda p: (
                p.is_archived,
                p.relationship != "self",
                str(p.created_at or ""),
                p.full_name.casefold(),
            )
        )
        active_count = sum(1 for item in items if not item.is_archived)
        archived_count = sum(1 for item in items if item.is_archived)
        visible = items if include_archived else [item for item in items if not item.is_archived]
        return {
            "profiles": visible,
            "count": len(visible),
            "active_count": active_count,
            "archived_count": archived_count,
        }

    @staticmethod
    def get_owned_profile(
        supabase: Any,
        user_id: str,
        profile_id: UUID,
    ) -> FamilyProfileItem:
        try:
            response, schema_extended = _with_profile_schema_fallback(
                lambda: (
                    supabase.table("health_profiles")
                    .select(_EXTENDED_PROFILE_SELECT)
                    .eq("id", str(profile_id))
                    .eq("user_id", user_id)
                    .limit(1)
                    .execute()
                ),
                lambda: (
                    supabase.table("health_profiles")
                    .select(_MINIMAL_PROFILE_SELECT)
                    .eq("id", str(profile_id))
                    .eq("user_id", user_id)
                    .limit(1)
                    .execute()
                ),
            )
        except Exception as exc:
            raise HTTPException(status_code=502, detail="Unable to load health profile") from exc

        rows = getattr(response, "data", None) or []
        if not rows or str(rows[0].get("user_id") or user_id) != user_id:
            raise HTTPException(status_code=404, detail="Health profile not found")
        return _serialize_profile(rows[0], schema_extended=schema_extended)

    @staticmethod
    def create_profile(
        supabase: Any,
        user_id: str,
        payload: FamilyProfileCreateRequest,
    ) -> FamilyProfileItem:
        extended_row: dict[str, Any] = {
            "user_id": user_id,
            "full_name": payload.full_name,
            "relationship": payload.relationship,
            "date_of_birth": payload.date_of_birth.isoformat() if payload.date_of_birth else None,
            "sex_category": payload.sex_category,
            "pregnancy_status": payload.pregnancy_status,
            "photo_url": payload.photo_url,
            "clinical_notes": payload.clinical_notes,
            "is_archived": False,
        }
        minimal_row: dict[str, Any] = {
            "user_id": user_id,
            "full_name": payload.full_name,
        }
        try:
            response, schema_extended = _with_profile_schema_fallback(
                lambda: (
                    supabase.table("health_profiles")
                    .insert(extended_row)
                    .select(_EXTENDED_PROFILE_SELECT)
                    .single()
                    .execute()
                ),
                lambda: (
                    supabase.table("health_profiles")
                    .insert(minimal_row)
                    .select(_MINIMAL_PROFILE_SELECT)
                    .single()
                    .execute()
                ),
            )
        except Exception as exc:
            raise HTTPException(status_code=502, detail="Unable to create family health profile") from exc

        created = getattr(response, "data", None)
        if not isinstance(created, dict) or not created.get("id"):
            raise HTTPException(status_code=502, detail="Health profile creation returned an empty result")
        return _serialize_profile(created, schema_extended=schema_extended)

    @staticmethod
    def update_profile(
        supabase: Any,
        user_id: str,
        profile_id: UUID,
        payload: FamilyProfileUpdateRequest,
    ) -> FamilyProfileItem:
        existing = HealthProfileService.get_owned_profile(supabase, user_id, profile_id)
        provided_fields = payload.model_fields_set
        if not provided_fields:
            return existing

        next_sex = payload.sex_category if "sex_category" in provided_fields else existing.sex_category
        next_preg = payload.pregnancy_status if "pregnancy_status" in provided_fields else existing.pregnancy_status
        if next_preg is not None and next_preg not in {"not_pregnant", "unknown"} and next_sex == "male":
            raise HTTPException(
                status_code=422,
                detail="Pregnancy status is inconsistent with the selected sex category.",
            )

        updates: dict[str, Any] = {}
        if "full_name" in provided_fields and payload.full_name is not None:
            updates["full_name"] = payload.full_name
        if "relationship" in provided_fields and payload.relationship is not None:
            updates["relationship"] = payload.relationship
        if "date_of_birth" in provided_fields:
            updates["date_of_birth"] = (
                payload.date_of_birth.isoformat() if payload.date_of_birth else None
            )
        if "sex_category" in provided_fields:
            updates["sex_category"] = payload.sex_category
        if "pregnancy_status" in provided_fields:
            updates["pregnancy_status"] = payload.pregnancy_status
        if "photo_url" in provided_fields:
            updates["photo_url"] = payload.photo_url
        if "clinical_notes" in provided_fields:
            updates["clinical_notes"] = payload.clinical_notes
        if "is_archived" in provided_fields and payload.is_archived is not None:
            updates["is_archived"] = payload.is_archived

        if not existing.schema_extended:
            extended_only = {
                k: v for k, v in updates.items() if k != "full_name"
            }
            if extended_only and "full_name" not in updates:
                raise HTTPException(
                    status_code=409,
                    detail="Apply the family profile database migration in Supabase before editing family metadata.",
                )
            updates = {k: v for k, v in updates.items() if k == "full_name"}

        if not updates:
            return existing

        try:
            response, schema_extended = _with_profile_schema_fallback(
                lambda: (
                    supabase.table("health_profiles")
                    .update(updates)
                    .eq("id", str(profile_id))
                    .eq("user_id", user_id)
                    .select(_EXTENDED_PROFILE_SELECT)
                    .execute()
                ),
                lambda: (
                    supabase.table("health_profiles")
                    .update({k: v for k, v in updates.items() if k == "full_name"})
                    .eq("id", str(profile_id))
                    .eq("user_id", user_id)
                    .select(_MINIMAL_PROFILE_SELECT)
                    .execute()
                ),
            )
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=502, detail="Unable to update health profile") from exc

        rows = getattr(response, "data", None) or []
        if not rows:
            raise HTTPException(status_code=404, detail="Health profile not found")
        return _serialize_profile(rows[0], schema_extended=schema_extended)
