from typing import Any, Callable
from uuid import UUID

from fastapi import HTTPException

from backend.services.document_naming import (
    execute_with_optional_display_name,
    resolve_document_display_name,
)

PAGE_SIZE = 500
ID_BATCH_SIZE = 100


def _chunks(items: list[str], size: int):
    for start in range(0, len(items), size):
        yield items[start : start + size]


def _fetch_all_pages(query_factory: Callable[[], Any]) -> list[dict[str, Any]]:
    """Fetch every matching row in bounded pages, failing closed without an exact count."""
    rows: list[dict[str, Any]] = []
    offset = 0
    while True:
        response = query_factory().range(offset, offset + PAGE_SIZE - 1).execute()
        page = response.data or []
        total = response.count
        if total is None:
            raise RuntimeError("PostgREST exact count is required to prevent truncated results")
        if not page and offset < total:
            raise RuntimeError("PostgREST returned an empty page before its exact count")
        rows.extend(page)
        offset += len(page)
        if offset >= total:
            return rows


class HealthTimelineService:
    """Fetch verified timeline records through the caller's RLS-scoped client."""

    @staticmethod
    def get_verified_records(
        supabase: Any,
        user_id: str,
        *,
        limit: int | None = 50,
        offset: int = 0,
        profile_id: UUID | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        try:
            profiles = _fetch_all_pages(
                lambda: supabase.table("health_profiles")
                .select("id, full_name", count="exact")
                .eq("user_id", user_id)
            )
            profile_names = {
                str(row["id"]): row.get("full_name")
                for row in profiles
                if row.get("id")
            }
            if profile_id is not None:
                if str(profile_id) not in profile_names:
                    raise HTTPException(status_code=404, detail="Health profile not found")
                profile_ids = [str(profile_id)]
            else:
                profile_ids = list(profile_names)
            if not profile_ids:
                return [], 0

            documents: list[dict[str, Any]] = []
            for profile_batch in _chunks(profile_ids, ID_BATCH_SIZE):
                documents.extend(
                    execute_with_optional_display_name(
                        lambda profile_batch=profile_batch: _fetch_all_pages(
                            lambda profile_batch=profile_batch: (
                                supabase.table("medical_documents")
                                .select(
                                    "id, profile_id, document_type, file_name, display_name, storage_path, report_date, extraction_status, extracted_data",
                                    count="exact",
                                )
                                .in_("profile_id", profile_batch)
                            )
                        ),
                        lambda profile_batch=profile_batch: _fetch_all_pages(
                            lambda profile_batch=profile_batch: (
                                supabase.table("medical_documents")
                                .select(
                                    "id, profile_id, document_type, file_name, storage_path, report_date, extraction_status, extracted_data",
                                    count="exact",
                                )
                                .in_("profile_id", profile_batch)
                            )
                        ),
                    )
                )
            document_by_id = {
                row["id"]: row for row in documents if row.get("id") is not None
            }
            document_ids = list(document_by_id)
            if not document_ids:
                return [], 0

            records: list[dict[str, Any]] = []
            for document_batch in _chunks(document_ids, ID_BATCH_SIZE):
                records.extend(
                    _fetch_all_pages(
                        lambda document_batch=document_batch: (
                            supabase.table("health_records")
                            .select(
                                "id, document_id, test_name, value, unit, reference_min, reference_max, status, verified, created_at",
                                count="exact",
                            )
                            .in_("document_id", document_batch)
                            .eq("verified", True)
                        )
                    )
                )
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=502, detail="Unable to retrieve health records") from exc

        result = []
        for record in records:
            document = document_by_id.get(record.get("document_id"))
            if document is None or record.get("verified") is not True:
                continue
            result.append({
                "id": record.get("id"),
                "test_name": record.get("test_name"),
                "value": record.get("value"),
                "unit": record.get("unit"),
                "reference_range": {"min": record.get("reference_min"), "max": record.get("reference_max")},
                "status": record.get("status"),
                "verified": True,
                "created_at": record.get("created_at"),
                "report_date": document.get("report_date"),
                "source_document": {
                    "id": document.get("id"),
                    "document_type": document.get("document_type"),
                    "file_name": document.get("file_name"),
                    "display_name": resolve_document_display_name(
                        document,
                        profile_name=profile_names.get(str(document.get("profile_id"))),
                    ),
                    "storage_path": document.get("storage_path"),
                    "extraction_status": document.get("extraction_status"),
                },
            })

        # Report date is the clinical chronology. Missing dates sort after dated records.
        result.sort(
            key=lambda item: (
                item["report_date"] is not None,
                item["report_date"] or "",
                item["id"] or "",
            ),
            reverse=True,
        )
        total = len(result)
        return result[offset : None if limit is None else offset + limit], total
