import math
import re
import unicodedata
from typing import Any
from uuid import UUID

from fastapi import HTTPException

from backend.services.health_timeline_service import ID_BATCH_SIZE, _chunks, _fetch_all_pages

_NUMBER = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$", re.IGNORECASE)


def _test_key(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    normalized = unicodedata.normalize("NFKD", value)
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    return " ".join(re.findall(r"[\w]+", normalized.casefold(), flags=re.UNICODE))


def _unit_key(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    return re.sub(r"\s+", "", value.strip().replace("μ", "u").replace("µ", "u"))


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        result = float(value)
    elif isinstance(value, str) and _NUMBER.fullmatch(value.strip()):
        result = float(value.strip())
    else:
        return None
    return result if math.isfinite(result) else None


def _source(document: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(document["id"]),
        "file_name": document.get("file_name"),
        "document_type": document.get("document_type"),
        "report_date": document.get("report_date"),
    }


class ReportComparisonService:
    @staticmethod
    def compare(
        supabase: Any,
        user_id: str,
        previous_document_id: UUID,
        latest_document_id: UUID,
    ) -> dict[str, Any]:
        if previous_document_id == latest_document_id:
            raise HTTPException(status_code=422, detail="Select two different documents")

        try:
            profiles = _fetch_all_pages(
                lambda: supabase.table("health_profiles")
                .select("id", count="exact")
                .eq("user_id", user_id)
            )
            profile_ids = list(dict.fromkeys(row["id"] for row in profiles if row.get("id")))
            if not profile_ids:
                raise HTTPException(status_code=404, detail="Document not found")

            selected_ids = {str(previous_document_id), str(latest_document_id)}
            documents: list[dict[str, Any]] = []
            for profile_batch in _chunks(profile_ids, ID_BATCH_SIZE):
                documents.extend(
                    _fetch_all_pages(
                        lambda profile_batch=profile_batch: (
                            supabase.table("medical_documents")
                            .select("id, profile_id, document_type, file_name, report_date", count="exact")
                            .in_("profile_id", profile_batch)
                            .in_("id", selected_ids)
                        )
                    )
                )
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=502, detail="Unable to retrieve comparison documents") from exc

        document_by_id = {str(row.get("id")): row for row in documents}
        if set(document_by_id) != selected_ids:
            # Do not disclose whether an unknown document exists under another user.
            raise HTTPException(status_code=404, detail="Document not found")
        previous_document = document_by_id[str(previous_document_id)]
        latest_document = document_by_id[str(latest_document_id)]
        previous_date, latest_date = previous_document.get("report_date"), latest_document.get("report_date")
        if not previous_date or not latest_date:
            raise HTTPException(status_code=422, detail="Both documents need report dates to compare")
        if str(previous_date) > str(latest_date):
            raise HTTPException(status_code=422, detail="Previous document must not be newer than latest document")

        try:
            records = _fetch_all_pages(
                lambda: supabase.table("health_records")
                .select("id, document_id, test_name, value, unit, reference_min, reference_max, status, verified", count="exact")
                .in_("document_id", list(selected_ids))
                .eq("verified", True)
            )
        except Exception as exc:
            raise HTTPException(status_code=502, detail="Unable to retrieve comparison records") from exc

        previous_records: dict[str, list[dict[str, Any]]] = {}
        latest_records: dict[str, list[dict[str, Any]]] = {}
        for record in records:
            if record.get("verified") is not True:
                continue
            key = _test_key(record.get("test_name"))
            if not key:
                continue
            target = previous_records if str(record.get("document_id")) == str(previous_document_id) else latest_records
            target.setdefault(key, []).append(record)

        comparisons = []
        for key in sorted(set(previous_records) | set(latest_records)):
            before = previous_records.get(key, [])
            after = latest_records.get(key, [])
            test_name = (before or after)[0].get("test_name") or "Unnamed test"
            kind = "matched"
            difference = percentage_change = None
            if not before:
                kind = "latest_only"
            elif not after:
                kind = "previous_only"
            elif len(before) != 1 or len(after) != 1:
                kind = "ambiguous"
            elif not _unit_key(before[0].get("unit")) or _unit_key(before[0].get("unit")) != _unit_key(after[0].get("unit")):
                kind = "unit_mismatch"
            else:
                before_value, after_value = _number(before[0].get("value")), _number(after[0].get("value"))
                if before_value is not None and after_value is not None:
                    difference = after_value - before_value
                    if before_value != 0:
                        percentage_change = (difference / abs(before_value)) * 100

            comparisons.append({
                "test_name": test_name,
                "kind": kind,
                "previous": [ReportComparisonService._record_value(record) for record in before],
                "latest": [ReportComparisonService._record_value(record) for record in after],
                "difference": difference,
                "percentage_change": percentage_change,
            })

        comparisons.sort(key=lambda row: str(row["test_name"]).casefold())
        return {
            "previous_document": _source(previous_document),
            "latest_document": _source(latest_document),
            "comparisons": comparisons,
            "count": len(comparisons),
        }

    @staticmethod
    def _record_value(record: dict[str, Any]) -> dict[str, Any]:
        return {
            "value": record.get("value"),
            "unit": record.get("unit"),
            "reference_min": record.get("reference_min"),
            "reference_max": record.get("reference_max"),
            "status": record.get("status"),
        }
