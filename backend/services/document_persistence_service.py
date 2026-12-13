
"""JWT-scoped persistence for uploaded medical documents and confirmed results."""

from __future__ import annotations

import re
import logging
from datetime import date
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4


BUCKET = "medical-documents"
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
PDF_SIGNATURE = b"%PDF-"

DOCUMENT_TYPES = {
    ".pdf": ("application/pdf", PDF_SIGNATURE),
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
    """Validate a PDF upload's MIME type, size, and file signature."""
    if not data:
        raise ValueError("Uploaded document is empty")

    if len(data) > MAX_UPLOAD_BYTES:
        raise OverflowError("Document exceeds the 10 MB upload limit")

    extension = Path(file_name).suffix.lower()
    expected = DOCUMENT_TYPES.get(extension)

    if expected is None:
        raise ValueError("Only PDF files are supported")

    expected_type, _signature = expected

    validate_pdf(data, content_type)

    return expected_type, extension


def _data(response: Any) -> list[dict[str, Any]]:
    return getattr(response, "data", None) or []


def require_owned_profile(
    client: Any,
    profile_id: UUID,
    user_id: str,
) -> None:
    rows = _data(
        client.table("health_profiles")
        .select("id")
        .eq("id", str(profile_id))
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )

    if not rows:
        raise LookupError("Health profile not found")


_PLAIN_NUMBER = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$")


def validate_confirmation_matches_extraction(
    client: Any,
    *,
    user_id: str,
    document_id: UUID,
    records: list[dict[str, Any]],
) -> None:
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

    if (
        document.get("document_type") != "lab_report"
        or document.get("extraction_status") != "pending_confirmation"
    ):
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

    for result in results:
        if not isinstance(result, dict):
            raise ValueError(
                "Document extraction cannot be confirmed"
            )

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

        unit = result.get("unit")

        expected.append(
            {
                "test_name": name.strip(),
                "value": value,
                "unit": (
                    unit.strip()
                    if isinstance(unit, str) and unit.strip()
                    else None
                ),
                "reference_min": None,
                "reference_max": None,
                "status": None,
            }
        )

    if records != expected:
        raise ValueError(
            "Confirmation must match the persisted extraction exactly"
        )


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
    extraction_status: str = "pending_confirmation",
) -> tuple[UUID, str]:
    """
    Store the original PDF and create its metadata row.

    The extraction can initially be None when the document is saved
    before Gemini processing.
    """
    document_id = document_id or uuid4()
    path = f"{user_id}/{document_id}{file_extension}"

    payload = {
        "id": str(document_id),
        "profile_id": str(profile_id),
        "document_type": document_type,
        "file_name": file_name,
        "storage_path": path,
        "report_date": report_date,
        "extraction_status": extraction_status,
        "extracted_data": extraction,
    }

    # First upload the original PDF to Supabase Storage.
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
        client.table("medical_documents").insert(payload).execute()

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
    """Load an owned pending document and its original PDF from private storage."""
    response = (
        client.table("medical_documents")
        .select(
            "id,profile_id,document_type,file_name,storage_path,extraction_status"
        )
        .eq("id", str(document_id))
        .execute()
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
) -> None:
    """
    Save successful extraction against an already-persisted document.

    The original PDF is not uploaded again.
    """
    try:
        response = (
            client.table("medical_documents")
            .update(
                {
                    "extracted_data": extraction,
                    "extraction_status": "pending_confirmation",
                    "report_date": report_date,
                }
            )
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
