from typing import Any

from fastapi import HTTPException


class HealthTimelineService:
    """Fetch verified timeline records through the caller's RLS-scoped client."""

    @staticmethod
    def get_verified_records(
        supabase: Any, user_id: str, *, limit: int = 50, offset: int = 0
    ) -> tuple[list[dict[str, Any]], int]:
        try:
            profiles_response = (
                supabase.table("health_profiles")
                .select("id")
                .eq("user_id", user_id)
                .execute()
            )
            profile_ids = [row["id"] for row in (profiles_response.data or [])]
            if not profile_ids:
                return [], 0

            documents_response = (
                supabase.table("medical_documents")
                .select("id, profile_id, document_type, file_name, storage_path, report_date, extraction_status")
                .in_("profile_id", profile_ids)
                .execute()
            )
            documents = documents_response.data or []
            document_ids = [row["id"] for row in documents]
            if not document_ids:
                return [], 0

            records_response = (
                supabase.table("health_records")
                .select(
                    "id, document_id, test_name, value, unit, reference_min, reference_max, status, verified, created_at",
                    count="exact",
                )
                .in_("document_id", document_ids)
                .eq("verified", True)
                .order("created_at", desc=True)
                .range(offset, offset + limit - 1)
                .execute()
            )
            records = records_response.data or []
            total = records_response.count if records_response.count is not None else len(records)
        except Exception as exc:
            raise HTTPException(status_code=502, detail="Unable to retrieve health records") from exc

        document_by_id = {document["id"]: document for document in documents}
        result = []
        for record in records:
            document = document_by_id.get(record.get("document_id"))
            if document is None:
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
                    "storage_path": document.get("storage_path"),
                    "extraction_status": document.get("extraction_status"),
                },
            })
        return result, total
