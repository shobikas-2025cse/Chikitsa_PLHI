from typing import Any
from uuid import UUID

from fastapi import HTTPException

from backend.services.document_naming import (
    execute_with_optional_display_name,
    resolve_document_display_name,
)
from backend.services.health_timeline_service import ID_BATCH_SIZE, _chunks, _fetch_all_pages


class DashboardService:
    @staticmethod
    def get_summary(
        supabase: Any,
        user_id: str,
        *,
        recent_limit: int = 10,
        profile_id: UUID | None = None,
    ) -> dict[str, Any]:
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
            owned_profile_ids = list(profile_names)
            if profile_id is not None:
                if str(profile_id) not in {str(pid) for pid in owned_profile_ids}:
                    raise HTTPException(status_code=404, detail="Health profile not found")
                profile_ids = [str(profile_id)]
            else:
                profile_ids = owned_profile_ids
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
                            )
                        ),
                    )
                )

            document_by_id = {
                str(row["id"]): row for row in documents if row.get("id") is not None
            }
            records: list[dict[str, Any]] = []
            for document_batch in _chunks(list(document_by_id), ID_BATCH_SIZE):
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
            raise HTTPException(status_code=502, detail="Unable to retrieve dashboard summary") from exc

        verified_records = []
        status_counts: dict[str, int] = {}
        for record in records:
            if record.get("verified") is not True:
                continue
            document = document_by_id.get(str(record.get("document_id")))
            if document is None:
                continue
            status = record.get("status")
            if isinstance(status, str) and status.strip():
                status_counts[status.strip()] = status_counts.get(status.strip(), 0) + 1
            verified_records.append({
                "id": record.get("id"),
                "test_name": record.get("test_name"),
                "value": record.get("value"),
                "unit": record.get("unit"),
                "reference_range": {
                    "min": record.get("reference_min"),
                    "max": record.get("reference_max"),
                },
                "status": status,
                "verified": True,
                "created_at": record.get("created_at"),
                "report_date": document.get("report_date"),
                "source_document": {
                    "id": document.get("id"),
                    "file_name": document.get("file_name"),
                    "display_name": resolve_document_display_name(
                        document,
                        profile_name=profile_names.get(str(document.get("profile_id"))),
                    ),
                    "document_type": document.get("document_type"),
                },
            })

        verified_records.sort(
            key=lambda item: (
                item["report_date"] is not None,
                item["report_date"] or "",
                item["created_at"] or "",
                str(item["id"] or ""),
            ),
            reverse=True,
        )
        report_dates = [item["report_date"] for item in verified_records if item["report_date"]]
        return {
            "total_verified_records": len(verified_records),
            "total_medical_documents": len(documents),
            "latest_report_date": max(report_dates) if report_dates else None,
            "recent_verified_records": verified_records[:recent_limit],
            "counts_by_status": dict(sorted(status_counts.items())),
        }
