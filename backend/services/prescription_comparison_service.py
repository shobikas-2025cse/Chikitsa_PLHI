"""Comparison of confirmed prescription items under the caller's RLS scope."""

from __future__ import annotations

import re
from datetime import date
from typing import Any
from uuid import UUID

from fastapi import HTTPException

from backend.services.document_naming import (
    execute_with_optional_display_name,
    resolve_document_display_name,
)
from backend.services.health_timeline_service import ID_BATCH_SIZE, _chunks, _fetch_all_pages

FIELDS = ("dosage", "frequency", "duration", "instructions")


def _normalized_name(value: Any) -> str:
    return " ".join(re.findall(r"[\w]+", value.casefold(), flags=re.UNICODE)) if isinstance(value, str) else ""


def _clean(value: Any) -> str | None:
    return value.strip() or None if isinstance(value, str) else None


def _report_date(value: Any) -> date | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        return None


class PrescriptionComparisonService:
    @staticmethod
    def _is_confirmed_document(document: dict[str, Any]) -> bool:
        extracted = document.get("extracted_data")
        return (
            document.get("extraction_status") == "confirmed"
            and isinstance(extracted, dict)
            and extracted.get("verification_status") == "confirmed"
        )

    @staticmethod
    def _owned_profile_names(client: Any, user_id: str) -> dict[str, str | None]:
        profiles = _fetch_all_pages(
            lambda: client.table("health_profiles").select("id, full_name", count="exact").eq("user_id", user_id)
        )
        return {
            str(row["id"]): row.get("full_name")
            for row in profiles
            if row.get("id")
        }

    @staticmethod
    def _owned_profiles(client: Any, user_id: str) -> list[str]:
        return list(PrescriptionComparisonService._owned_profile_names(client, user_id))

    @staticmethod
    def list_confirmed(
        client: Any,
        user_id: str,
        *,
        profile_id: UUID | None = None,
    ) -> list[dict[str, Any]]:
        try:
            profile_names = PrescriptionComparisonService._owned_profile_names(client, user_id)
            if profile_id is not None:
                if str(profile_id) not in profile_names:
                    raise HTTPException(status_code=404, detail="Health profile not found")
                profile_ids = [str(profile_id)]
            else:
                profile_ids = list(profile_names)
            if not profile_ids:
                return []
            documents: list[dict[str, Any]] = []
            for batch in _chunks(profile_ids, ID_BATCH_SIZE):
                documents.extend(
                    execute_with_optional_display_name(
                        lambda batch=batch: _fetch_all_pages(
                            lambda batch=batch: client.table("medical_documents")
                            .select("id, profile_id, document_type, file_name, display_name, report_date, extraction_status, extracted_data", count="exact")
                            .in_("profile_id", batch).eq("document_type", "prescription")
                            .eq("extraction_status", "confirmed")
                        ),
                        lambda batch=batch: _fetch_all_pages(
                            lambda batch=batch: client.table("medical_documents")
                            .select("id, profile_id, document_type, file_name, report_date, extraction_status, extracted_data", count="exact")
                            .in_("profile_id", batch).eq("document_type", "prescription")
                            .eq("extraction_status", "confirmed")
                        ),
                    )
                )
            documents = [
                {**doc, "profile_name": profile_names.get(str(doc.get("profile_id")))}
                for doc in documents
                if PrescriptionComparisonService._is_confirmed_document(doc)
            ]
            return PrescriptionComparisonService._attach_items(client, documents)
        except Exception as exc:
            if isinstance(exc, HTTPException):
                raise
            raise HTTPException(status_code=502, detail="Unable to retrieve confirmed prescriptions") from exc

    @staticmethod
    def compare(client: Any, user_id: str, previous_id: UUID, latest_id: UUID) -> dict[str, Any]:
        if previous_id == latest_id:
            raise HTTPException(status_code=422, detail="Select two different prescriptions")
        selected = {str(previous_id), str(latest_id)}
        try:
            profile_names = PrescriptionComparisonService._owned_profile_names(client, user_id)
            profile_ids = list(profile_names)
            if not profile_ids:
                raise HTTPException(status_code=404, detail="Prescription not found")
            documents: list[dict[str, Any]] = []
            for batch in _chunks(profile_ids, ID_BATCH_SIZE):
                documents.extend(
                    execute_with_optional_display_name(
                        lambda batch=batch: _fetch_all_pages(
                            lambda batch=batch: client.table("medical_documents")
                            .select("id, profile_id, document_type, file_name, display_name, report_date, extraction_status, extracted_data", count="exact")
                            .in_("profile_id", batch).in_("id", selected)
                        ),
                        lambda batch=batch: _fetch_all_pages(
                            lambda batch=batch: client.table("medical_documents")
                            .select("id, profile_id, document_type, file_name, report_date, extraction_status, extracted_data", count="exact")
                            .in_("profile_id", batch).in_("id", selected)
                        ),
                    )
                )
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=502, detail="Unable to retrieve comparison prescriptions") from exc

        by_id = {str(row.get("id")): row for row in documents}
        if set(by_id) != selected:
            raise HTTPException(status_code=404, detail="Prescription not found")
        previous_doc, latest_doc = by_id[str(previous_id)], by_id[str(latest_id)]
        if previous_doc.get("profile_id") != latest_doc.get("profile_id"):
            raise HTTPException(status_code=422, detail="Both prescriptions must belong to the same health profile")
        if any(doc.get("document_type") != "prescription" or not PrescriptionComparisonService._is_confirmed_document(doc)
               for doc in (previous_doc, latest_doc)):
            raise HTTPException(status_code=422, detail="Only confirmed prescriptions can be compared")
        previous_date, latest_date = _report_date(previous_doc.get("report_date")), _report_date(latest_doc.get("report_date"))
        if previous_date is not None and latest_date is not None and previous_date > latest_date:
            raise HTTPException(status_code=422, detail="First prescription must not be newer than second prescription")

        try:
            attached = PrescriptionComparisonService._attach_items(client, [previous_doc, latest_doc])
        except Exception as exc:
            raise HTTPException(status_code=502, detail="Unable to retrieve confirmed prescription items") from exc
        docs = {str(doc["id"]): doc for doc in attached}
        previous = docs.get(str(previous_id), {**previous_doc, "items": []})
        latest = docs.get(str(latest_id), {**latest_doc, "items": []})
        comparisons = PrescriptionComparisonService._compare_items(previous["items"], latest["items"])
        return {
            "previous_prescription": PrescriptionComparisonService._source(
                previous,
                profile_name=profile_names.get(str(previous.get("profile_id"))),
            ),
            "latest_prescription": PrescriptionComparisonService._source(
                latest,
                profile_name=profile_names.get(str(latest.get("profile_id"))),
            ),
            "comparisons": comparisons,
            "count": len(comparisons),
        }

    @staticmethod
    def _attach_items(client: Any, documents: list[dict[str, Any]]) -> list[dict[str, Any]]:
        ids = [str(doc["id"]) for doc in documents if doc.get("id")]
        items: list[dict[str, Any]] = []
        for batch in _chunks(ids, ID_BATCH_SIZE):
            if not batch:
                continue
            items.extend(_fetch_all_pages(
                lambda batch=batch: client.table("prescription_items")
                .select("id, document_id, medicine_name, dosage, frequency, duration, instructions, verified", count="exact")
                .in_("document_id", batch).eq("verified", True)
            ))
        grouped: dict[str, list[dict[str, Any]]] = {}
        for item in items:
            if item.get("verified") is True and str(item.get("document_id")) in ids:
                grouped.setdefault(str(item["document_id"]), []).append(item)
        return [{**doc, "items": grouped.get(str(doc.get("id")), [])} for doc in documents]

    @staticmethod
    def _source(document: dict[str, Any], *, profile_name: str | None = None) -> dict[str, Any]:
        return {
            "id": str(document["id"]),
            "file_name": document.get("file_name"),
            "display_name": resolve_document_display_name(document, profile_name=profile_name),
            "report_date": document.get("report_date"),
        }

    @staticmethod
    def _compare_items(previous: list[dict[str, Any]], latest: list[dict[str, Any]]) -> list[dict[str, Any]]:
        def group(items: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
            result: dict[str, list[dict[str, Any]]] = {}
            for item in items:
                key = _normalized_name(item.get("medicine_name"))
                if key:
                    result.setdefault(key, []).append(item)
            return result

        before, after = group(previous), group(latest)
        rows: list[dict[str, Any]] = []
        for key in sorted(set(before) | set(after)):
            old, new = before.get(key, []), after.get(key, [])
            name = (old or new)[0].get("medicine_name")
            if not old:
                status, changes = "added", []
            elif not new:
                status, changes = "discontinued", []
            elif len(old) != 1 or len(new) != 1:
                status, changes = "ambiguous", []
            else:
                changes = []
                for field in FIELDS:
                    old_value, new_value = _clean(old[0].get(field)), _clean(new[0].get(field))
                    if old_value is not None and new_value is not None and old_value != new_value:
                        changes.append({"field": field, "previous": old_value, "latest": new_value})
                status = "changed" if changes else "continued"
            rows.append({
                "medicine_name": name, "status": status,
                "previous": [{"id": row.get("id"), **{field: row.get(field) for field in FIELDS}} for row in old],
                "latest": [{"id": row.get("id"), **{field: row.get(field) for field in FIELDS}} for row in new],
                "field_changes": changes,
            })
        return rows
