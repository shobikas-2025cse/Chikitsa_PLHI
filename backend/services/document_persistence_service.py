
"""JWT-scoped persistence for uploaded medical documents and confirmed results."""

from __future__ import annotations

import re
import logging
from datetime import date
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from backend.services.document_naming import (
    clean_label,
    execute_with_optional_display_name,
    is_missing_display_name_column_error,
    resolve_document_display_name,
    sanitize_original_filename,
)
from backend.services.lab_normalization import (
    normalize_lab_result_fields,
    parse_plain_numeric,
)


BUCKET = "medical-documents"
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
PDF_SIGNATURE = b"%PDF-"
JPEG_SIGNATURE = b"\xff\xd8\xff"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

DOCUMENT_TYPES: dict[str, tuple[str, set[str], bytes]] = {
    ".pdf": ("application/pdf", {"application/pdf"}, PDF_SIGNATURE),
    ".jpg": ("image/jpeg", {"image/jpeg", "image/jpg", "image/pjpeg"}, JPEG_SIGNATURE),
    ".jpeg": ("image/jpeg", {"image/jpeg", "image/jpg", "image/pjpeg"}, JPEG_SIGNATURE),
    ".png": ("image/png", {"image/png"}, PNG_SIGNATURE),
}

_logger = logging.getLogger(__name__)


def _prescription_validation_category(error: Exception) -> str:
    """Map SQL errors to fixed diagnostic labels; never log database text."""
    message = str(error).lower()
    categories = (
        ("already exist", "duplicate_items_for_pending_document"),
        ("stored extraction is not a prescription", "nested_document_type_mismatch"),
        ("not awaiting confirmation", "outer_or_verification_status_mismatch"),
        ("not ready for confirmation", "nested_extraction_status_mismatch"),
        ("not a prescription", "document_type_mismatch"),
        ("medication extraction must be a json array", "medication_array_invalid"),
        ("medication extraction must contain", "medication_count_invalid"),
        ("stored medication extraction is invalid", "medication_entry_invalid"),
        ("medication extraction entries must be objects", "medication_entry_invalid"),
    )
    return next((category for phrase, category in categories if phrase in message), "validation_rejected")


def _safe_status(value: Any, allowed: set[str]) -> str:
    return value if isinstance(value, str) and value in allowed else "other_or_missing"


def _log_prescription_state_diagnostic(
    client: Any, document_id: UUID, category: str,
) -> None:
    """Log only allowlisted state and JSON shape under the caller's RLS scope."""
    try:
        rows = _data(
            client.table("medical_documents")
            .select("document_type,extraction_status,extracted_data")
            .eq("id", str(document_id))
            .limit(1)
            .execute()
        )
        if not rows:
            _logger.warning(
                "Prescription confirmation diagnostic: category=%s state=not_visible",
                category,
            )
            return
        document = rows[0]
        extracted = document.get("extracted_data")
        extracted = extracted if isinstance(extracted, dict) else {}
        fields = extracted.get("extracted_fields")
        fields = fields if isinstance(fields, dict) else {}
        medications = fields.get("medications")
        _logger.warning(
            "Prescription confirmation diagnostic: category=%s document_type=%s "
            "outer_status=%s nested_document_type=%s nested_extraction_status=%s "
            "verification_status=%s medications_shape=%s medication_count=%s",
            category,
            _safe_status(document.get("document_type"), {"prescription", "lab_report"}),
            _safe_status(document.get("extraction_status"), {"pending", "pending_confirmation", "confirmed"}),
            _safe_status(extracted.get("document_type"), {"prescription", "lab_report"}),
            _safe_status(extracted.get("extraction_status"), {"completed", "needs_review"}),
            _safe_status(extracted.get("verification_status"), {"pending_user_confirmation", "confirmed", "rejected"}),
            "array" if isinstance(medications, list) else "other_or_missing",
            len(medications) if isinstance(medications, list) else "unknown",
        )
    except Exception:
        # Diagnostics must not affect the API response and must never expose
        # exception text, which may contain request or document data.
        _logger.warning(
            "Prescription confirmation diagnostic: category=%s state=unavailable",
            category,
        )


class PersistenceError(Exception):
    """Safe persistence failure suitable for an API response."""


def validate_pdf(data: bytes, content_type: str | None) -> None:
    if (
        content_type is None
        or content_type.split(";")[0].strip().lower() != "application/pdf"
    ):
        raise ValueError("Content type must be application/pdf")

    if len(data) > MAX_UPLOAD_BYTES:
        raise OverflowError("PDF file exceeds the 10 MB upload limit")

    if not data.startswith(PDF_SIGNATURE):
        raise ValueError("Uploaded file is not a valid PDF document")


def validate_document(
    data: bytes,
    content_type: str | None,
    file_name: str,
) -> tuple[str, str]:
    """Validate a supported document upload's MIME type, size, and file signature."""
    if not data:
        raise ValueError("Uploaded document is empty")

    if len(data) > MAX_UPLOAD_BYTES:
        raise OverflowError("Document exceeds the 10 MB upload limit")

    extension = Path(file_name).suffix.lower()
    expected = DOCUMENT_TYPES.get(extension)

    if expected is None:
        raise ValueError("Only PDF, JPG, JPEG, and PNG files are supported")

    canonical_type, allowed_mimes, signature = expected
    normalized_mime = (
        content_type.split(";")[0].strip().lower()
        if isinstance(content_type, str)
        else ""
    )
    if normalized_mime not in allowed_mimes:
        raise ValueError(f"Content type must be {canonical_type}")

    if extension == ".pdf":
        validate_pdf(data, canonical_type)
    elif not data.startswith(signature):
        label = "JPEG" if canonical_type == "image/jpeg" else "PNG"
        raise ValueError(f"Uploaded file is not a valid {label} image")

    return canonical_type, extension


def _data(response: Any) -> list[dict[str, Any]]:
    return getattr(response, "data", None) or []


def require_owned_profile(
    client: Any,
    profile_id: UUID,
    user_id: str,
) -> str | None:
    rows = _data(
        client.table("health_profiles")
        .select("id, full_name")
        .eq("id", str(profile_id))
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )

    if not rows:
        raise LookupError("Health profile not found")
    return rows[0].get("full_name")


_PLAIN_NUMBER = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$")


def validate_confirmation_matches_extraction(
    client: Any,
    *,
    user_id: str,
    document_id: UUID,
    records: list[dict[str, Any]],
) -> int:
    """Ensure confirmation contains the persisted extraction verbatim as records."""
    try:
        rows = _data(
            client.table("medical_documents")
            .select(
                "id, profile_id, document_type, "
                "extraction_status, extracted_data"
            )
            .eq("id", str(document_id))
            .limit(1)
            .execute()
        )

        if not rows:
            raise LookupError("Document not found")

        document = rows[0]

        require_owned_profile(
            client,
            UUID(str(document["profile_id"])),
            user_id,
        )

    except LookupError:
        raise
    except Exception as exc:
        raise PersistenceError(
            "Unable to validate document confirmation"
        ) from exc

    if document.get("document_type") not in {"lab_report", "lab"}:
        raise ValueError(
            "Only pending laboratory documents can be confirmed "
            "through this endpoint"
        )

    if document.get("extraction_status") == "confirmed":
        return -1

    if document.get("extraction_status") != "pending_confirmation":
        raise ValueError(
            "Only pending laboratory documents can be confirmed "
            "through this endpoint"
        )

    extracted = document.get("extracted_data")
    fields = (
        extracted.get("extracted_fields")
        if isinstance(extracted, dict)
        else None
    )
    results = (
        fields.get("lab_results")
        if isinstance(fields, dict)
        else None
    )

    if not isinstance(results, list) or not results:
        raise ValueError(
            "Document has no extracted laboratory results to confirm"
        )

    expected: list[dict[str, Any]] = []
    excluded_count = 0

    for result in results:
        if not isinstance(result, dict):
            raise ValueError(
                "Document extraction cannot be confirmed"
            )

        if result.get("excluded") is True:
            excluded_count += 1
            continue

        name = result.get("parameter") or result.get("test_name")
        raw_value = result.get("result_value")

        if not isinstance(name, str) or not name.strip():
            raise ValueError(
                "Document extraction cannot be confirmed"
            )

        value = None

        if raw_value is not None and str(raw_value).strip():
            raw_text = str(raw_value).strip()

            if not _PLAIN_NUMBER.fullmatch(raw_text):
                raise ValueError(
                    "An extracted result is not numeric and cannot be confirmed"
                )

            value = float(raw_text)

        raw_status = result.get("flag") if result.get("flag") is not None else result.get("status")
        status_value = (
            raw_status.strip()
            if isinstance(raw_status, str) and raw_status.strip()
            else None
        )
        if value is None and status_value is None:
            raise ValueError(
                f"Extracted result '{name.strip()}' has no numeric value or status and cannot be confirmed"
            )

        unit = result.get("unit")
        ref_min = parse_plain_numeric(result.get("reference_min"))
        ref_max = parse_plain_numeric(result.get("reference_max"))

        expected.append(
            {
                "test_name": name.strip(),
                "value": value,
                "unit": (
                    unit.strip()
                    if isinstance(unit, str) and unit.strip()
                    else None
                ),
                "reference_min": ref_min,
                "reference_max": ref_max,
                "status": status_value,
            }
        )

    if not expected:
        raise ValueError(
            "Select at least one valid laboratory result to confirm"
        )

    if records != expected:
        raise ValueError(
            "Confirmation must match the persisted extraction exactly"
        )

    return excluded_count


def persist_document(
    client: Any,
    *,
    user_id: str,
    profile_id: UUID,
    document_type: str,
    file_name: str,
    pdf_bytes: bytes,
    extraction: dict[str, Any] | None = None,
    content_type: str = "application/pdf",
    file_extension: str = ".pdf",
    document_id: UUID | None = None,
    report_date: str | None = None,
    display_name: str | None = None,
    extraction_status: str = "pending_confirmation",
) -> tuple[UUID, str]:
    """
    Store the original document and create its metadata row.

    The extraction can initially be None when the document is saved
    before Gemini processing.
    """
    document_id = document_id or uuid4()
    path = f"{user_id}/{document_id}{file_extension}"
    preserved_name = sanitize_original_filename(file_name, default="document")
    resolved_display_name = clean_label(display_name) or preserved_name

    payload = {
        "id": str(document_id),
        "profile_id": str(profile_id),
        "document_type": document_type,
        "file_name": preserved_name,
        "display_name": resolved_display_name,
        "storage_path": path,
        "report_date": report_date,
        "extraction_status": extraction_status,
        "extracted_data": extraction,
    }

    # First upload the original document to Supabase Storage.
    try:
        client.storage.from_(BUCKET).upload(
            path,
            pdf_bytes,
            file_options={
                "content-type": content_type,
                "upsert": "false",
            },
        )
    except Exception as exc:
        raise PersistenceError(
            "Unable to store uploaded document"
        ) from exc

    # Then create the metadata row.
    try:
        try:
            client.table("medical_documents").insert(payload).execute()
        except Exception as exc:
            if not is_missing_display_name_column_error(exc):
                raise
            fallback_payload = {
                key: value for key, value in payload.items() if key != "display_name"
            }
            client.table("medical_documents").insert(fallback_payload).execute()

    except Exception as exc:
        # Compensate by deleting the uploaded file if metadata insertion fails.
        try:
            client.storage.from_(BUCKET).remove([path])
        except Exception as cleanup_exc:
            raise PersistenceError(
                "Document metadata save failed and uploaded file cleanup failed"
            ) from cleanup_exc

        raise PersistenceError(
            "Unable to save document metadata"
        ) from exc

    return document_id, path


def get_pending_document_for_retry(
    client,
    *,
    document_id: UUID,
    user_id: str,
) -> tuple[dict, bytes]:
    """Load an owned pending document and its original file from private storage."""
    response = execute_with_optional_display_name(
        lambda: (
            client.table("medical_documents")
            .select(
                "id,profile_id,document_type,file_name,display_name,storage_path,extraction_status"
            )
            .eq("id", str(document_id))
            .execute()
        ),
        lambda: (
            client.table("medical_documents")
            .select(
                "id,profile_id,document_type,file_name,storage_path,extraction_status"
            )
            .eq("id", str(document_id))
            .execute()
        ),
    )

    rows = response.data or []
    if not rows:
        raise LookupError("Document not found.")

    document = rows[0]

    if not document.get("profile_id"):
        raise LookupError("Document profile not found.")

    require_owned_profile(
        client,
        UUID(str(document["profile_id"])),
        user_id,
    )

    if document.get("extraction_status") != "pending":
        raise ValueError("Only pending documents can be retried.")

    storage_path = document.get("storage_path")
    if not storage_path:
        raise PersistenceError("The original document is unavailable.")

    try:
        pdf_bytes = client.storage.from_(BUCKET).download(storage_path)
    except Exception as exc:
        raise PersistenceError(
            "Could not retrieve the saved document from storage."
        ) from exc

    if not isinstance(pdf_bytes, bytes) or not pdf_bytes:
        raise PersistenceError("The saved document is empty or unavailable.")

    return document, pdf_bytes

def update_document_extraction(
    client: Any,
    *,
    document_id: UUID,
    extraction: dict[str, Any],
    report_date: str | None = None,
    display_name: str | None = None,
) -> None:
    """
    Save successful extraction against an already-persisted document.

    The original file in storage and file_name are never modified.
    """
    update_fields: dict[str, Any] = {
        "extracted_data": extraction,
        "extraction_status": "pending_confirmation",
        "report_date": report_date,
    }
    cleaned_display_name = clean_label(display_name)
    if cleaned_display_name:
        update_fields["display_name"] = cleaned_display_name

    try:
        try:
            response = (
                client.table("medical_documents")
                .update(update_fields)
                .eq("id", str(document_id))
                .select("id")
                .execute()
            )
        except Exception as exc:
            if "display_name" not in update_fields or not is_missing_display_name_column_error(exc):
                raise
            fallback_fields = {
                key: value for key, value in update_fields.items() if key != "display_name"
            }
            response = (
                client.table("medical_documents")
                .update(fallback_fields)
                .eq("id", str(document_id))
                .select("id")
                .execute()
            )

        if not _data(response):
            raise PersistenceError(
                "Document extraction update affected no document"
            )

    except PersistenceError:
        raise

    except Exception as exc:
        raise PersistenceError(
            "Unable to save document extraction"
        ) from exc


def save_document_report_date(
    client: Any,
    *,
    document_id: UUID,
    user_id: str,
    report_date: date,
) -> dict[str, str]:
    """Save a date explicitly supplied by the owner for a lab report."""
    try:
        rows = _data(
            client.table("medical_documents")
            .select("id, profile_id, document_type, extraction_status")
            .eq("id", str(document_id))
            .limit(1)
            .execute()
        )
        if not rows:
            raise LookupError("Document not found")
        document = rows[0]
        profile_id = document.get("profile_id")
        if not profile_id:
            raise LookupError("Document not found")
        require_owned_profile(client, UUID(str(profile_id)), user_id)
    except LookupError:
        raise
    except Exception as exc:
        raise PersistenceError("Unable to validate report date document") from exc

    if document.get("document_type") not in {"lab_report", "lab"}:
        raise ValueError("Report dates can only be set for laboratory reports")
    if document.get("extraction_status") not in {"pending_confirmation", "confirmed"}:
        raise ValueError("Only reviewable or confirmed laboratory reports can be dated")

    normalized_date = report_date.isoformat()
    try:
        response = (
            client.table("medical_documents")
            .update({"report_date": normalized_date})
            .eq("id", str(document_id))
            .select("id")
            .execute()
        )
        if not _data(response):
            raise LookupError("Document not found")
    except LookupError:
        raise
    except Exception as exc:
        raise PersistenceError("Unable to save report date") from exc
    return {"report_date": normalized_date}


def confirm_document(
    client: Any,
    *,
    document_id: UUID,
    records: list[dict[str, Any]],
) -> dict[str, Any]:
    """Invoke the reviewed transaction RPC; call remains gated until migration exists."""
    try:
        return client.rpc(
            "confirm_medical_document",
            {
                "p_document_id": str(document_id),
                "p_records": records,
            },
        ).execute().data

    except Exception as exc:
        code = getattr(exc, "code", None)

        if code == "P0002":
            raise LookupError("Document not found") from exc

        if code == "P0001":
            message = str(exc).lower()

            if "already confirmed" in message:
                return {
                    "status": "already_confirmed",
                    "records_inserted": 0,
                }

            if "not authorized" in message:
                raise LookupError("Document not found") from exc

            raise ValueError(
                "Invalid confirmation request"
            ) from exc

        if code == "22023":
            raise ValueError(
                "Invalid confirmation request"
            ) from exc

        raise PersistenceError(
            "Unable to confirm document; confirm_medical_document migration must be applied"
        ) from exc


def _prescription_rpc(
    client: Any,
    function_name: str,
    document_id: UUID,
) -> dict[str, Any]:
    try:
        result = client.rpc(
            function_name,
            {"p_document_id": str(document_id)},
        ).execute().data

    except Exception as exc:
        code = getattr(exc, "code", None)

        if code == "P0002":
            raise LookupError("Document not found") from exc

        if code in {"P0001", "22023"}:
            message = str(exc).lower()
            if code == "P0001" and "already confirmed" in message:
                return {"status": "already_confirmed", "items_inserted": 0}
            _log_prescription_state_diagnostic(
                client, document_id, _prescription_validation_category(exc),
            )
            raise ValueError(
                "Prescription document is not in a valid state for this action"
            ) from exc

        raise PersistenceError(
            "Unable to update prescription document; the proposal migration must be applied"
        ) from exc

    if not isinstance(result, dict):
        raise PersistenceError(
            "Prescription document action returned an invalid result"
        )

    return result


def confirm_prescription_document(
    client: Any,
    *,
    document_id: UUID,
) -> dict[str, Any]:
    """Confirm only persisted medication extraction through the atomic RPC."""
    result = _prescription_rpc(
        client,
        "confirm_prescription_document",
        document_id,
    )

    if result.get("status") == "already_confirmed":
        return {
            "status": "already_confirmed",
            "items_inserted": 0,
        }

    count = result.get("items_inserted")

    if (
        result.get("status") != "confirmed"
        or type(count) is not int
        or count < 1
    ):
        raise PersistenceError(
            "Prescription confirmation returned an invalid result"
        )

    return {
        "status": "confirmed",
        "items_inserted": count,
    }


def reject_prescription_document(
    client: Any,
    *,
    document_id: UUID,
) -> dict[str, Any]:
    """Persist document-level rejection through the atomic RPC."""
    result = _prescription_rpc(
        client,
        "reject_prescription_document",
        document_id,
    )

    if result.get("status") not in {
        "rejected",
        "already_rejected",
    }:
        raise PersistenceError(
            "Prescription rejection returned an invalid result"
        )

    return {"status": result["status"]}


_LAB_DOCUMENT_TYPES = {"lab", "lab_report"}
_RECOVERABLE_EXTENSIONS = (".pdf", ".jpg", ".jpeg", ".png")


def _chunks(items: list[str], size: int = 100):
    for start in range(0, len(items), size):
        yield items[start : start + size]


def _execute_paginated(query_factory) -> list[dict[str, Any]]:
    """Fetch all rows with PostgREST pagination when range/count is available."""
    rows: list[dict[str, Any]] = []
    offset = 0
    page_size = 500
    while True:
        query = query_factory()
        if hasattr(query, "range"):
            response = query.range(offset, offset + page_size - 1).execute()
        else:
            response = query.execute()
        page = getattr(response, "data", None) or []
        total = getattr(response, "count", None)
        rows.extend(page)
        if total is None or not hasattr(query, "range"):
            return rows
        offset += len(page)
        if not page or offset >= total:
            return rows


def _detect_file_format(file_name: str | None, storage_path: str | None) -> str:
    for candidate in (file_name, storage_path):
        if isinstance(candidate, str) and candidate.strip():
            ext = Path(candidate.strip()).suffix.lower()
            if ext in {".pdf", ".jpg", ".jpeg", ".png"}:
                return ext.lstrip(".").upper()
    return "UNKNOWN"


def _has_valid_extracted_fields(extracted_data: Any) -> bool:
    if not isinstance(extracted_data, dict):
        return False
    fields = extracted_data.get("extracted_fields")
    return isinstance(fields, dict) and (
        isinstance(fields.get("lab_results"), list)
        or isinstance(fields.get("medications"), list)
    )


def _fetch_verified_counts_by_document(
    client: Any, document_ids: list[str],
) -> tuple[dict[str, int], dict[str, int]]:
    health_counts: dict[str, int] = {}
    rx_counts: dict[str, int] = {}
    if not document_ids:
        return health_counts, rx_counts
    for batch in _chunks(document_ids):
        rows = _execute_paginated(
            lambda batch=batch: client.table("health_records")
            .select("id, document_id, verified", count="exact")
            .in_("document_id", batch)
            .eq("verified", True)
        )
        for row in rows:
            if row.get("verified") is True and row.get("document_id"):
                doc_id = str(row["document_id"])
                health_counts[doc_id] = health_counts.get(doc_id, 0) + 1
        try:
            rx_rows = _execute_paginated(
                lambda batch=batch: client.table("prescription_items")
                .select("id, document_id, verified", count="exact")
                .in_("document_id", batch)
                .eq("verified", True)
            )
            for row in rx_rows:
                if row.get("verified") is True and row.get("document_id"):
                    doc_id = str(row["document_id"])
                    rx_counts[doc_id] = rx_counts.get(doc_id, 0) + 1
        except Exception:
            # Prescription items table may be absent in unit mocks; fail safe without breaking lab counts.
            pass
    return health_counts, rx_counts


def _build_document_lifecycle_summary(
    document: dict[str, Any],
    *,
    profile_name: str | None,
    verified_health_count: int,
    verified_rx_count: int,
) -> dict[str, Any]:
    doc_type = str(document.get("document_type") or "").strip().lower() or "lab_report"
    is_prescription = doc_type == "prescription"
    verified_count = verified_rx_count if is_prescription else verified_health_count
    raw_status = str(document.get("extraction_status") or "pending").strip().lower()
    extracted = document.get("extracted_data")
    nested_verification = (
        str(extracted.get("verification_status") or "").strip().lower()
        if isinstance(extracted, dict)
        else ""
    )
    has_extracted = _has_valid_extracted_fields(extracted)
    storage_path = document.get("storage_path")
    has_original_file = isinstance(storage_path, str) and bool(storage_path.strip())
    report_date = document.get("report_date")
    has_report_date = isinstance(report_date, str) and bool(report_date.strip())

    recovery_needed = False
    recovery_reason: str | None = None
    can_resume_review = False
    can_retry_extraction = False

    if (
        verified_count > 0
        or raw_status in {"confirmed", "complete"}
        or nested_verification == "confirmed"
    ):
        confirmation_status = "confirmed"
        processing_status = "extraction_completed"
        lifecycle_stage = "Confirmed"
        if verified_count > 0 and raw_status not in {"confirmed", "complete"}:
            recovery_needed = True
            recovery_reason = "Verified records exist; document status can be synchronized to confirmed."
    elif raw_status == "rejected" or nested_verification == "rejected":
        confirmation_status = "rejected"
        processing_status = "extraction_completed"
        lifecycle_stage = "Rejected"
    elif raw_status == "pending_confirmation":
        if has_extracted:
            confirmation_status = "pending_confirmation"
            processing_status = "extraction_completed"
            lifecycle_stage = "Pending confirmation"
            can_resume_review = True
        else:
            confirmation_status = "failed"
            processing_status = "failed"
            lifecycle_stage = "Failed"
            recovery_needed = True
            recovery_reason = "Extraction metadata is incomplete; recover and retry extraction."
            can_retry_extraction = has_original_file
    else:
        confirmation_status = "pending_extraction"
        if has_original_file:
            processing_status = "uploaded"
            lifecycle_stage = "Uploaded"
            can_retry_extraction = True
        else:
            processing_status = "failed"
            lifecycle_stage = "Failed"
            recovery_needed = True
            recovery_reason = "Original storage path is missing; run safe recovery check."

    if not has_original_file and not recovery_needed:
        recovery_needed = True
        recovery_reason = "Original storage path is not linked; run safe recovery check."

    comparison_eligible = False
    comparison_ineligible_reason: str | None = None
    if doc_type in _LAB_DOCUMENT_TYPES:
        if confirmation_status == "confirmed":
            if not has_report_date:
                comparison_ineligible_reason = "Report date is missing. Add the report date in Timeline or Review to compare."
            elif verified_count == 0:
                comparison_ineligible_reason = "No verified laboratory measurements are linked to this report."
            else:
                comparison_eligible = True
        elif confirmation_status == "pending_confirmation":
            comparison_ineligible_reason = "Pending your review and confirmation before it becomes available for comparison."
        elif confirmation_status == "rejected":
            comparison_ineligible_reason = "Rejected document cannot be used for comparison."
        else:
            comparison_ineligible_reason = "Extraction has not completed yet. Retry extraction and confirm results first."
    elif is_prescription:
        comparison_ineligible_reason = "Prescriptions are compared in the Prescription Comparison section."
    else:
        comparison_ineligible_reason = "Only confirmed laboratory reports can be compared."

    return {
        "id": str(document["id"]),
        "profile_id": str(document["profile_id"]),
        "profile_name": profile_name,
        "document_type": document.get("document_type") or "lab_report",
        "file_name": document.get("file_name") or "Unnamed document",
        "display_name": resolve_document_display_name(document, profile_name=profile_name),
        "file_format": _detect_file_format(document.get("file_name"), storage_path),
        "storage_path": storage_path if has_original_file else None,
        "has_original_file": has_original_file,
        "created_at": document.get("created_at"),
        "report_date": report_date if has_report_date else None,
        "processing_status": processing_status,
        "extraction_status": document.get("extraction_status") or "pending",
        "confirmation_status": confirmation_status,
        "lifecycle_stage": lifecycle_stage,
        "verified_record_count": verified_count,
        "has_extracted_data": has_extracted,
        "can_resume_review": can_resume_review,
        "can_retry_extraction": can_retry_extraction,
        "comparison_eligible": comparison_eligible,
        "comparison_ineligible_reason": comparison_ineligible_reason,
        "recovery_needed": recovery_needed,
        "recovery_reason": recovery_reason,
    }


def list_user_documents(
    client: Any,
    *,
    user_id: str,
    profile_id: UUID | None = None,
) -> dict[str, Any]:
    """List uploaded medical documents owned by the user (optionally filtered by profile)."""
    try:
        profiles = _execute_paginated(
            lambda: client.table("health_profiles")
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
                raise LookupError("Health profile not found")
            target_profile_ids = [str(profile_id)]
        else:
            target_profile_ids = list(profile_names)

        if not target_profile_ids:
            return {"documents": [], "count": 0, "status_counts": {}}

        documents: list[dict[str, Any]] = []
        for batch in _chunks(target_profile_ids):
            documents.extend(
                execute_with_optional_display_name(
                    lambda batch=batch: _execute_paginated(
                        lambda: client.table("medical_documents")
                        .select(
                            "id, profile_id, document_type, file_name, display_name, storage_path, "
                            "report_date, extraction_status, extracted_data, created_at",
                            count="exact",
                        )
                        .in_("profile_id", batch)
                    ),
                    lambda batch=batch: _execute_paginated(
                        lambda: client.table("medical_documents")
                        .select(
                            "id, profile_id, document_type, file_name, storage_path, "
                            "report_date, extraction_status, extracted_data, created_at",
                            count="exact",
                        )
                        .in_("profile_id", batch)
                    ),
                )
            )

        document_ids = [str(doc["id"]) for doc in documents if doc.get("id")]
        health_counts, rx_counts = _fetch_verified_counts_by_document(client, document_ids)
    except LookupError:
        raise
    except Exception as exc:
        raise PersistenceError("Unable to retrieve medical documents") from exc

    documents.sort(
        key=lambda doc: (
            str(doc.get("created_at") or ""),
            str(doc.get("report_date") or ""),
            str(doc.get("id") or ""),
        ),
        reverse=True,
    )

    summaries: list[dict[str, Any]] = []
    status_counts: dict[str, int] = {}
    for doc in documents:
        pid = str(doc.get("profile_id") or "")
        doc_id = str(doc.get("id") or "")
        summary = _build_document_lifecycle_summary(
            doc,
            profile_name=profile_names.get(pid),
            verified_health_count=health_counts.get(doc_id, 0),
            verified_rx_count=rx_counts.get(doc_id, 0),
        )
        summaries.append(summary)
        stage = summary["confirmation_status"]
        status_counts[stage] = status_counts.get(stage, 0) + 1

    return {
        "documents": summaries,
        "count": len(summaries),
        "status_counts": status_counts,
    }


def _load_owned_document(
    client: Any,
    *,
    document_id: UUID,
    user_id: str,
) -> tuple[dict[str, Any], str | None]:
    rows = _data(
        execute_with_optional_display_name(
            lambda: client.table("medical_documents")
            .select(
                "id, profile_id, document_type, file_name, display_name, storage_path, "
                "report_date, extraction_status, extracted_data, created_at"
            )
            .eq("id", str(document_id))
            .limit(1)
            .execute(),
            lambda: client.table("medical_documents")
            .select(
                "id, profile_id, document_type, file_name, storage_path, "
                "report_date, extraction_status, extracted_data, created_at"
            )
            .eq("id", str(document_id))
            .limit(1)
            .execute(),
        )
    )
    if not rows:
        raise LookupError("Document not found")
    document = rows[0]
    pid = document.get("profile_id")
    if not pid:
        raise LookupError("Document not found")
    profile_rows = _data(
        client.table("health_profiles")
        .select("id, full_name")
        .eq("id", str(pid))
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    if not profile_rows:
        raise LookupError("Document not found")
    return document, profile_rows[0].get("full_name")


def get_user_document_detail(
    client: Any,
    *,
    document_id: UUID,
    user_id: str,
) -> dict[str, Any]:
    """Return full metadata, extraction payload, and verified records for an owned document."""
    try:
        document, profile_name = _load_owned_document(
            client, document_id=document_id, user_id=user_id
        )
        doc_id = str(document["id"])
        health_rows = _execute_paginated(
            lambda: client.table("health_records")
            .select("id, document_id, test_name, value, unit, reference_min, reference_max, status, verified, created_at", count="exact")
            .eq("document_id", doc_id)
            .eq("verified", True)
        )
        rx_rows: list[dict[str, Any]] = []
        try:
            rx_rows = _execute_paginated(
                lambda: client.table("prescription_items")
                .select("id, document_id, medicine_name, dosage, frequency, duration, instructions, verified", count="exact")
                .eq("document_id", doc_id)
                .eq("verified", True)
            )
        except Exception:
            pass
    except LookupError:
        raise
    except Exception as exc:
        raise PersistenceError("Unable to load document details") from exc

    verified_health = [row for row in health_rows if row.get("verified") is True]
    verified_rx = [row for row in rx_rows if row.get("verified") is True]
    extracted_payload = document.get("extracted_data")
    if (
        isinstance(extracted_payload, dict)
        and document.get("document_type") in {"lab_report", "lab"}
        and document.get("extraction_status") == "pending_confirmation"
    ):
        fields = extracted_payload.get("extracted_fields")
        if isinstance(fields, dict) and isinstance(fields.get("lab_results"), list):
            normalized_rows = [
                normalize_lab_result_fields(item) if isinstance(item, dict) else item
                for item in fields["lab_results"]
            ]
            extracted_payload = {
                **extracted_payload,
                "extracted_fields": {**fields, "lab_results": normalized_rows},
            }
    summary = _build_document_lifecycle_summary(
        document,
        profile_name=profile_name,
        verified_health_count=len(verified_health),
        verified_rx_count=len(verified_rx),
    )
    return {
        "document": summary,
        "extraction": extracted_payload,
        "verified_records": verified_rx if summary["document_type"] == "prescription" else verified_health,
    }


def get_user_document_file(
    client: Any,
    *,
    document_id: UUID,
    user_id: str,
) -> tuple[bytes, str, str]:
    """Download the original document bytes from private storage for the owning user."""
    try:
        document, _ = _load_owned_document(
            client, document_id=document_id, user_id=user_id
        )
    except LookupError:
        raise
    except Exception as exc:
        raise PersistenceError("Unable to verify document access") from exc

    storage_path = document.get("storage_path")
    if not isinstance(storage_path, str) or not storage_path.strip():
        raise LookupError("Original document file is not available in storage")

    try:
        file_bytes = client.storage.from_(BUCKET).download(storage_path)
    except Exception as exc:
        raise PersistenceError("Could not retrieve the original document from private storage") from exc

    if not isinstance(file_bytes, bytes) or not file_bytes:
        raise LookupError("Original document file is empty or unavailable")

    file_name = str(document.get("file_name") or "document")
    ext = Path(storage_path).suffix.lower() or Path(file_name).suffix.lower()
    if ext in DOCUMENT_TYPES:
        content_type = DOCUMENT_TYPES[ext][0]
    elif file_bytes.startswith(PDF_SIGNATURE):
        content_type = "application/pdf"
    elif file_bytes.startswith(JPEG_SIGNATURE):
        content_type = "image/jpeg"
    elif file_bytes.startswith(PNG_SIGNATURE):
        content_type = "image/png"
    else:
        content_type = "application/octet-stream"

    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", Path(file_name).name) or f"document{ext}"
    return file_bytes, content_type, safe_name


def recover_user_document(
    client: Any,
    *,
    document_id: UUID,
    user_id: str,
) -> dict[str, Any]:
    """Safely reconcile storage path or inconsistent status without deleting or fabricating data."""
    try:
        document, profile_name = _load_owned_document(
            client, document_id=document_id, user_id=user_id
        )
        doc_id = str(document["id"])
        health_counts, rx_counts = _fetch_verified_counts_by_document(client, [doc_id])
    except LookupError:
        raise
    except Exception as exc:
        raise PersistenceError("Unable to inspect document for recovery") from exc

    actions_taken: list[str] = []
    updates: dict[str, Any] = {}
    storage_path = document.get("storage_path")

    if not isinstance(storage_path, str) or not storage_path.strip():
        try:
            objects = client.storage.from_(BUCKET).list(user_id) or []
            names = {
                obj.get("name")
                for obj in objects
                if isinstance(obj, dict) and isinstance(obj.get("name"), str)
            }
            for ext in _RECOVERABLE_EXTENSIONS:
                candidate_name = f"{doc_id}{ext}"
                if candidate_name in names:
                    relinked_path = f"{user_id}/{candidate_name}"
                    updates["storage_path"] = relinked_path
                    document["storage_path"] = relinked_path
                    actions_taken.append("Re-linked original document file from private storage.")
                    break
        except Exception:
            pass

    is_rx = str(document.get("document_type") or "").strip().lower() == "prescription"
    verified_count = rx_counts.get(doc_id, 0) if is_rx else health_counts.get(doc_id, 0)
    raw_status = str(document.get("extraction_status") or "pending").strip().lower()
    extracted_data = document.get("extracted_data")

    if verified_count > 0 and raw_status not in {"confirmed", "complete"}:
        updates["extraction_status"] = "confirmed"
        document["extraction_status"] = "confirmed"
        if isinstance(extracted_data, dict):
            updated_extracted = {**extracted_data, "verification_status": "confirmed"}
            updates["extracted_data"] = updated_extracted
            document["extracted_data"] = updated_extracted
        actions_taken.append("Synchronized document status to confirmed to match verified records.")
    elif (
        raw_status == "pending_confirmation"
        and not _has_valid_extracted_fields(extracted_data)
        and verified_count == 0
    ):
        updates["extraction_status"] = "pending"
        document["extraction_status"] = "pending"
        actions_taken.append("Reset incomplete extraction state to pending so extraction can be retried.")

    resolved_name = resolve_document_display_name(document, profile_name=profile_name)
    current_name = clean_label(document.get("display_name"))
    is_user_edited = isinstance(extracted_data, dict) and extracted_data.get("display_name_edited") is True
    if resolved_name and not is_user_edited and resolved_name != current_name:
        updates["display_name"] = resolved_name
        document["display_name"] = resolved_name
        if isinstance(extracted_data, dict):
            updated_extracted = {**(updates.get("extracted_data") or extracted_data), "display_name": resolved_name}
            updates["extracted_data"] = updated_extracted
            document["extracted_data"] = updated_extracted
        actions_taken.append("Populated document display name from available metadata.")

    if updates:
        try:
            try:
                client.table("medical_documents").update(updates).eq("id", doc_id).execute()
            except Exception as exc:
                if "display_name" not in updates or not is_missing_display_name_column_error(exc):
                    raise
                fallback_updates = {
                    key: value for key, value in updates.items() if key != "display_name"
                }
                if fallback_updates:
                    client.table("medical_documents").update(fallback_updates).eq("id", doc_id).execute()
                elif "Populated document display name from available metadata." in actions_taken:
                    actions_taken.remove("Populated document display name from available metadata.")
        except Exception as exc:
            raise PersistenceError("Unable to save recovered document metadata") from exc

    summary = _build_document_lifecycle_summary(
        document,
        profile_name=profile_name,
        verified_health_count=health_counts.get(doc_id, 0),
        verified_rx_count=rx_counts.get(doc_id, 0),
    )
    return {"document": summary, "actions_taken": actions_taken}


def update_document_display_name(
    client: Any,
    *,
    document_id: UUID,
    user_id: str,
    display_name: str,
) -> dict[str, str]:
    """Update only the human-readable display_name on an owned document.

    Never modifies file_name, storage_path, or stored file objects.
    """
    cleaned_name = clean_label(display_name)
    if not cleaned_name:
        raise ValueError("Display name must not be empty or a placeholder")
    cleaned_name = cleaned_name[:200].rstrip()

    try:
        document, _ = _load_owned_document(
            client, document_id=document_id, user_id=user_id
        )
    except LookupError:
        raise
    except Exception as exc:
        raise PersistenceError("Unable to verify document ownership") from exc

    doc_id = str(document["id"])
    updates: dict[str, Any] = {"display_name": cleaned_name}
    extracted = document.get("extracted_data")
    if isinstance(extracted, dict):
        updates["extracted_data"] = {
            **extracted,
            "display_name": cleaned_name,
            "display_name_edited": True,
        }

    try:
        try:
            client.table("medical_documents").update(updates).eq("id", doc_id).execute()
        except Exception as exc:
            if not is_missing_display_name_column_error(exc):
                raise
            if "extracted_data" not in updates:
                raise PersistenceError(
                    "Apply the medical_documents.display_name migration before renaming unextracted documents"
                ) from exc
            client.table("medical_documents").update(
                {"extracted_data": updates["extracted_data"]}
            ).eq("id", doc_id).execute()
    except PersistenceError:
        raise
    except Exception as exc:
        raise PersistenceError("Unable to update document display name") from exc

    return {
        "file_name": str(document.get("file_name") or "Unnamed document"),
        "display_name": cleaned_name,
    }


def update_lab_review_results(
    client: Any,
    *,
    document_id: UUID,
    user_id: str,
    results: list[dict[str, Any]],
) -> dict[str, Any]:
    """Persist user-reviewed lab result corrections while retaining original evidence."""
    try:
        document, _ = _load_owned_document(
            client, document_id=document_id, user_id=user_id
        )
    except LookupError:
        raise
    except Exception as exc:
        raise PersistenceError("Unable to load document for review corrections") from exc

    if (
        document.get("document_type") not in {"lab_report", "lab"}
        or document.get("extraction_status") != "pending_confirmation"
    ):
        raise ValueError(
            "Only pending laboratory documents can be edited before confirmation"
        )

    extracted = document.get("extracted_data")
    if not isinstance(extracted, dict):
        raise ValueError("Document has no extracted data to edit")

    fields = extracted.get("extracted_fields")
    existing_results = (
        fields.get("lab_results")
        if isinstance(fields, dict) and isinstance(fields.get("lab_results"), list)
        else []
    )

    updated_lab_results: list[dict[str, Any]] = []
    for item in results:
        test_name = str(item.get("test_name") or "").strip()
        if not test_name:
            raise ValueError("Every laboratory result must have a test name")

        value = item.get("value")
        if value is not None and not isinstance(value, (int, float)):
            raise ValueError(f"Result '{test_name}' has an invalid numeric value")

        ref_min = item.get("reference_min")
        ref_max = item.get("reference_max")
        if ref_min is not None and ref_max is not None and ref_min > ref_max:
            raise ValueError(
                f"Reference minimum exceeds maximum for '{test_name}'"
            )

        raw_status = item.get("status")
        status_text = (
            raw_status.strip()
            if isinstance(raw_status, str) and raw_status.strip()
            else None
        )
        excluded = bool(item.get("excluded"))
        if not excluded and value is None and status_text is None:
            raise ValueError(
                f"Result '{test_name}' must have a numeric value or textual status before confirmation, or be marked pending/excluded."
            )

        source_idx = item.get("source_index")
        existing = (
            existing_results[source_idx]
            if isinstance(source_idx, int)
            and 0 <= source_idx < len(existing_results)
            and isinstance(existing_results[source_idx], dict)
            else {}
        )

        unit_raw = item.get("unit")
        unit_text = (
            unit_raw.strip()
            if isinstance(unit_raw, str) and unit_raw.strip()
            else None
        )
        ref_range_raw = item.get("reference_range")
        ref_range_text = (
            ref_range_raw.strip()
            if isinstance(ref_range_raw, str) and ref_range_raw.strip()
            else None
        )
        if ref_range_text is None and (ref_min is not None or ref_max is not None):
            if ref_min is not None and ref_max is not None:
                ref_range_text = f"{ref_min:g} - {ref_max:g}"
            elif ref_min is not None:
                ref_range_text = f">= {ref_min:g}"
            elif ref_max is not None:
                ref_range_text = f"<= {ref_max:g}"

        formatted_value: str | None = None
        if value is not None:
            formatted_value = format(float(value), "f")
            if "." in formatted_value:
                formatted_value = formatted_value.rstrip("0").rstrip(".") or "0"

        updated_lab_results.append(
            {
                "test_name": existing.get("test_name") or test_name,
                "parameter": test_name,
                "result_value": formatted_value,
                "unit": unit_text,
                "reference_range": ref_range_text,
                "reference_min": float(ref_min) if ref_min is not None else None,
                "reference_max": float(ref_max) if ref_max is not None else None,
                "flag": status_text,
                "normalization_warning": existing.get("normalization_warning"),
                "excluded": excluded,
                "report_date": existing.get("report_date"),
                "evidence_text": existing.get("evidence_text"),
                "needs_review": bool(excluded),
                "review_reason": (
                    "Excluded by user during review; remains unconfirmed."
                    if excluded
                    else None
                ),
            }
        )

    updated_extracted = {
        **extracted,
        "extracted_fields": {
            **(fields if isinstance(fields, dict) else {}),
            "lab_results": updated_lab_results,
        },
    }
    if "original_lab_results" not in updated_extracted and existing_results:
        updated_extracted["original_lab_results"] = existing_results

    try:
        response = (
            client.table("medical_documents")
            .update({"extracted_data": updated_extracted})
            .eq("id", str(document["id"]))
            .select("id")
            .execute()
        )
        if not _data(response):
            raise PersistenceError("Review corrections affected no document")
    except PersistenceError:
        raise
    except Exception as exc:
        raise PersistenceError("Unable to save reviewed lab results") from exc

    return updated_extracted
