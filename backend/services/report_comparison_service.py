import math
import re
import unicodedata
from datetime import date
from typing import Any
from uuid import UUID

from fastapi import HTTPException

from backend.services.document_naming import (
    execute_with_optional_display_name,
    resolve_document_display_name,
)
from backend.services.health_timeline_service import ID_BATCH_SIZE, _chunks, _fetch_all_pages

_NUMBER = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$", re.IGNORECASE)
_TEST_ALIASES = {
    "hb": "hemoglobin",
    "hgb": "hemoglobin",
    "haemoglobin": "hemoglobin",
    "rbc": "red blood cell count",
    "rbc count": "red blood cell count",
    "red blood cells": "red blood cell count",
    "red blood cell": "red blood cell count",
    "wbc": "white blood cell count",
    "wbc count": "white blood cell count",
    "white blood cells": "white blood cell count",
    "white blood cell": "white blood cell count",
    "neutrophils": "neutrophil percentage",
    "neutrophil": "neutrophil percentage",
    "neutrophil percent": "neutrophil percentage",
    "neutrophils percentage": "neutrophil percentage",
    "lymphocytes": "lymphocyte percentage",
    "lymphocyte": "lymphocyte percentage",
    "lymphocyte percent": "lymphocyte percentage",
    "lymphocytes percentage": "lymphocyte percentage",
    "monocytes": "monocyte percentage",
    "monocyte": "monocyte percentage",
    "monocyte percent": "monocyte percentage",
    "monocytes percentage": "monocyte percentage",
    "eosinophils": "eosinophil percentage",
    "eosinophil": "eosinophil percentage",
    "eosinophil percent": "eosinophil percentage",
    "eosinophils percentage": "eosinophil percentage",
    "basophils": "basophil percentage",
    "basophil": "basophil percentage",
    "basophil percent": "basophil percentage",
    "basophils percentage": "basophil percentage",
    "plt": "platelet count",
    "platelet": "platelet count",
    "platelets": "platelet count",
    "hct": "hematocrit",
    "haematocrit": "hematocrit",
    "pcv": "hematocrit",
    "packed cell volume": "hematocrit",
    "mcv": "mean corpuscular volume",
    "mch": "mean corpuscular hemoglobin",
    "mean corpuscular haemoglobin": "mean corpuscular hemoglobin",
    "mchc": "mean corpuscular hemoglobin concentration",
    "mean corpuscular haemoglobin concentration": "mean corpuscular hemoglobin concentration",
}


def _test_key(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    normalized = unicodedata.normalize("NFKD", value)
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    key = " ".join(re.findall(r"[\w]+", normalized.casefold(), flags=re.UNICODE))
    return _TEST_ALIASES.get(key, key)


def _report_date(value: Any) -> date | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        return None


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
        "display_name": resolve_document_display_name(document),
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
                    execute_with_optional_display_name(
                        lambda profile_batch=profile_batch: _fetch_all_pages(
                            lambda profile_batch=profile_batch: (
                                supabase.table("medical_documents")
                                .select(
                                    "id, profile_id, document_type, file_name, display_name, report_date, extracted_data",
                                    count="exact",
                                )
                                .in_("profile_id", profile_batch)
                                .in_("id", selected_ids)
                            )
                        ),
                        lambda profile_batch=profile_batch: _fetch_all_pages(
                            lambda profile_batch=profile_batch: (
                                supabase.table("medical_documents")
                                .select(
                                    "id, profile_id, document_type, file_name, report_date, extracted_data",
                                    count="exact",
                                )
                                .in_("profile_id", profile_batch)
                                .in_("id", selected_ids)
                            )
                        ),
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
        if previous_document.get("profile_id") != latest_document.get("profile_id"):
            raise HTTPException(status_code=422, detail="Both documents must belong to the same health profile")
        supported_lab_types = {"lab", "lab_report"}
        if any(str(doc.get("document_type") or "").strip().casefold() not in supported_lab_types
               for doc in (previous_document, latest_document)):
            raise HTTPException(status_code=422, detail="Only laboratory reports can be compared")
        previous_date, latest_date = previous_document.get("report_date"), latest_document.get("report_date")
        parsed_previous_date, parsed_latest_date = _report_date(previous_date), _report_date(latest_date)
        if parsed_previous_date is None or parsed_latest_date is None:
            raise HTTPException(status_code=422, detail="Both documents need report dates to compare")
        if parsed_previous_date > parsed_latest_date:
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

        document_ids = {str(previous_document_id), str(latest_document_id)}
        previous_records: dict[str, list[dict[str, Any]]] = {}
        latest_records: dict[str, list[dict[str, Any]]] = {}
        for record in records:
            if record.get("verified") is not True:
                continue
            if str(record.get("document_id")) not in document_ids:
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
                    difference = float(f"{after_value - before_value:.12g}")
                    if before_value != 0:
                        percentage_change = (difference / abs(before_value)) * 100

            previous_value = before[0] if len(before) == 1 else None
            latest_value = after[0] if len(after) == 1 else None
            warnings = []
            if kind == "unit_mismatch":
                warnings.append("Units differ; no numeric comparison was performed.")
            elif kind == "ambiguous":
                warnings.append("Multiple results matched this test name; values were not compared.")
            elif kind in {"previous_only", "latest_only"}:
                warnings.append("This test is present in only one selected report.")
            elif kind == "matched" and (previous_value is None or latest_value is None
                                          or _number(previous_value.get("value")) is None
                                          or _number(latest_value.get("value")) is None):
                warnings.append("A numeric value is missing or invalid; no change was calculated.")
            comparisons.append({
                "test_name": test_name,
                "kind": kind,
                "previous": [ReportComparisonService._record_value(record) for record in before],
                "latest": [ReportComparisonService._record_value(record) for record in after],
                "previous_report_date": previous_document.get("report_date"),
                "latest_report_date": latest_document.get("report_date"),
                "previous_document_id": str(previous_document_id),
                "latest_document_id": str(latest_document_id),
                "present_in_both": bool(before and after),
                "difference": difference,
                "percentage_change": percentage_change,
                "warnings": warnings,
                "explanation": (
                    f"{test_name} changed from {_number(previous_value['value'])} {previous_value.get('unit') or ''} "
                    f"on {previous_document.get('report_date')} to {_number(latest_value['value'])} "
                    f"{latest_value.get('unit') or ''} on {latest_document.get('report_date')}. "
                    + ("The value is unchanged." if difference == 0 else
                       f"This is an {'increase' if difference > 0 else 'decrease'} of {abs(difference)} "
                       f"{latest_value.get('unit') or ''}.")
                ) if kind == "matched" and previous_value is not None and latest_value is not None
                    and difference is not None else None,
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
