import math
import re
from datetime import date
from typing import Any, Callable
from uuid import UUID

from fastapi import HTTPException

from backend.services.document_naming import (
    execute_with_optional_display_name,
    resolve_document_display_name,
)


PAGE_SIZE = 500
ID_BATCH_SIZE = 100


def _fetch_all_pages(query_factory: Callable[[], Any]) -> list[dict[str, Any]]:
    """Read every matching row using exact counts and bounded PostgREST ranges."""
    rows: list[dict[str, Any]] = []
    offset = 0
    while True:
        response = query_factory().range(offset, offset + PAGE_SIZE - 1).execute()
        page = response.data or []
        rows.extend(page)
        total = response.count
        if total is None:
            raise RuntimeError("PostgREST exact count is required to prevent truncated trend results")
        if not page:
            if offset < total:
                raise RuntimeError("PostgREST returned an empty page before its exact count")
            return rows
        offset += len(page)
        if offset >= total:
            return rows


def _numeric_value(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        parsed = float(value)
    elif isinstance(value, str) and re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?", value.strip()):
        parsed = float(value.strip())
    else:
        return None
    return parsed if math.isfinite(parsed) else None


def _chunks(items: list[str], size: int):
    for start in range(0, len(items), size):
        yield items[start : start + size]


class HealthTrendsService:
    """Return verified numeric readings from documents owned by the current user."""

    @staticmethod
    def get_trend(
        supabase: Any,
        user_id: str,
        test_name: str,
        *,
        start_date: date | None = None,
        end_date: date | None = None,
        limit: int = 50,
        offset: int = 0,
        profile_id: UUID | None = None,
    ) -> dict[str, Any]:
        normalized_test_name = test_name.strip()
        if not normalized_test_name:
            raise HTTPException(status_code=422, detail="test_name must not be blank")
        if start_date and end_date and start_date > end_date:
            raise HTTPException(status_code=422, detail="start_date must be on or before end_date")

        try:
            profiles = _fetch_all_pages(
                lambda: supabase.table("health_profiles")
                .select("id", count="exact")
                .eq("user_id", user_id)
            )
            owned_ids = list(dict.fromkeys(str(row["id"]) for row in profiles if row.get("id")))
            if profile_id is not None:
                if str(profile_id) not in owned_ids:
                    raise HTTPException(status_code=404, detail="Health profile not found")
                profile_ids = [str(profile_id)]
            else:
                profile_ids = owned_ids
            if not profile_ids:
                return HealthTrendsService._response(normalized_test_name, [], limit, offset)

            documents: list[dict[str, Any]] = []
            for profile_batch in _chunks(profile_ids, ID_BATCH_SIZE):
                def document_query(profile_batch=profile_batch, *, include_display_name: bool = True):
                    fields = (
                        "id, profile_id, file_name, display_name, document_type, report_date, extracted_data"
                        if include_display_name
                        else "id, profile_id, file_name, document_type, report_date, extracted_data"
                    )
                    query = (
                        supabase.table("medical_documents")
                        .select(fields, count="exact")
                        .in_("profile_id", profile_batch)
                    )
                    if start_date:
                        query = query.gte("report_date", start_date.isoformat())
                    if end_date:
                        query = query.lte("report_date", end_date.isoformat())
                    return query

                documents.extend(
                    execute_with_optional_display_name(
                        lambda profile_batch=profile_batch: _fetch_all_pages(
                            lambda: document_query(profile_batch, include_display_name=True)
                        ),
                        lambda profile_batch=profile_batch: _fetch_all_pages(
                            lambda: document_query(profile_batch, include_display_name=False)
                        ),
                    )
                )

            document_by_id = {
                row["id"]: row for row in documents if row.get("id") is not None
            }
            document_ids = list(document_by_id)
            if not document_ids:
                return HealthTrendsService._response(normalized_test_name, [], limit, offset)

            records: list[dict[str, Any]] = []
            for document_batch in _chunks(document_ids, ID_BATCH_SIZE):
                records.extend(
                    _fetch_all_pages(
                        lambda document_batch=document_batch: (
                            supabase.table("health_records")
                            .select(
                                "id, document_id, test_name, value, unit, reference_min, reference_max, status, verified",
                                count="exact",
                            )
                            .in_("document_id", document_batch)
                            .eq("test_name", normalized_test_name)
                            .eq("verified", True)
                        )
                    )
                )

            readings: list[dict[str, Any]] = []
            seen_record_ids: set[str] = set()
            for record in records:
                record_id = record.get("id")
                document = document_by_id.get(record.get("document_id"))
                numeric_value = _numeric_value(record.get("value"))
                # Fail closed on malformed rows or an unexpected response outside the filters.
                if (
                    not document
                    or record.get("verified") is not True
                    or record.get("test_name") != normalized_test_name
                    or numeric_value is None
                    or (record_id is not None and str(record_id) in seen_record_ids)
                ):
                    continue
                if record_id is not None:
                    seen_record_ids.add(str(record_id))
                readings.append({
                    "test_name": record.get("test_name"),
                    "value": numeric_value,
                    "unit": record.get("unit"),
                    "reference_min": record.get("reference_min"),
                    "reference_max": record.get("reference_max"),
                    "status": record.get("status"),
                    "report_date": document.get("report_date"),
                    "source_document_name": document.get("file_name"),
                    "source_document_display_name": resolve_document_display_name(document),
                    "document_type": document.get("document_type"),
                })
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=502, detail="Unable to retrieve health trend readings") from exc

        readings.sort(key=lambda item: (item["report_date"] is None, item["report_date"] or ""))
        return HealthTrendsService._response(normalized_test_name, readings, limit, offset)

    @staticmethod
    def _response(
        test_name: str, readings: list[dict[str, Any]], limit: int, offset: int
    ) -> dict[str, Any]:
        total = len(readings)
        page = readings[offset : offset + limit]
        grouped: dict[str | None, list[dict[str, Any]]] = {}
        unit_keys: dict[str | None, str | None] = {}
        for reading in page:
            unit = reading.get("unit")
            # Preserve unit case; only whitespace is normalized for safe grouping.
            key = re.sub(r"\s+", "", unit) if isinstance(unit, str) else None
            grouped.setdefault(key, []).append(reading)
            unit_keys[key] = unit

        if total == 0:
            message = "No verified numeric readings were found for this test and date range."
        elif total == 1:
            message = "Only one verified reading is available; at least two are needed to show historical change."
        elif not page:
            message = "No readings are available at this offset."
        else:
            message = None

        return {
            "test_name": test_name,
            "readings": page,
            "unit_series": [
                {"unit": unit_keys[key], "readings": unit_readings}
                for key, unit_readings in grouped.items()
            ],
            "count": len(page),
            "insufficient_history": total < 2,
            "message": message,
            "pagination": {
                "limit": limit,
                "offset": offset,
                "total": total,
                "has_more": offset + len(page) < total,
            },
        }
