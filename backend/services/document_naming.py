"""Conservative medical record display naming and original filename preservation."""

from __future__ import annotations

import re
from typing import Any, Callable

MAX_DISPLAY_NAME_LENGTH = 200
_PLACEHOLDER_LABELS = {
    "unknown",
    "n/a",
    "na",
    "none",
    "null",
    "not specified",
    "not available",
    "unavailable",
    "not provided",
    "medical document",
    "unnamed document",
}
_GENERIC_PATIENT_TOKENS = {
    "patient",
    "self",
    "mr",
    "mrs",
    "ms",
    "miss",
    "dr",
    "master",
    "baby",
}
_GENERIC_PRESCRIPTION_CATEGORIES = {
    "prescription",
    "prescription form",
    "medical prescription",
    "medical prescription form",
    "doctor prescription",
    "rx",
    "rx form",
}
_GENERIC_LAB_CATEGORIES = {
    "lab report",
    "laboratory report",
    "lab test report",
    "pathology report",
    "diagnostic report",
}


def sanitize_original_filename(raw_filename: str | None, default: str = "document") -> str:
    """Strip directory prefixes across OSes while preserving the exact uploaded filename."""
    if not isinstance(raw_filename, str):
        return default
    cleaned = raw_filename.replace("\x00", "").strip()
    if not cleaned:
        return default
    parts = [part for part in re.split(r"[\\/]+", cleaned) if part and part not in {".", ".."}]
    return parts[-1] if parts else default


def clean_label(value: Any) -> str | None:
    """Normalize whitespace and discard empty or placeholder metadata labels."""
    if not isinstance(value, str):
        return None
    normalized = " ".join(value.strip().split())
    if not normalized or normalized.casefold() in _PLACEHOLDER_LABELS:
        return None
    return normalized


def normalize_patient_name(value: Any) -> str | None:
    """Return a clean patient name when reliable, rejecting generic placeholders."""
    cleaned = clean_label(value)
    if not cleaned:
        return None
    folded = re.sub(r"[.:]+$", "", cleaned.casefold()).strip()
    if folded in _GENERIC_PATIENT_TOKENS or folded.isdigit():
        return None
    return cleaned


def normalize_document_category(
    document_type: str | None,
    report_category: Any = None,
    *,
    provider_name: Any = None,
    allow_type_fallback: bool = True,
) -> str | None:
    """Normalize extracted report category and fall back cleanly to document type."""
    category = clean_label(report_category)
    provider = clean_label(provider_name)
    doc_type = str(document_type or "").strip().lower()

    if category and provider:
        if category.casefold() == provider.casefold():
            category = None
        elif category.casefold().startswith(provider.casefold()):
            remainder = category[len(provider) :].lstrip(" -–—:|,")
            category = clean_label(remainder)

    if category:
        folded = category.casefold()
        if folded in _GENERIC_PRESCRIPTION_CATEGORIES:
            return "Prescription"
        if folded in _GENERIC_LAB_CATEGORIES:
            return "Lab Report"
        return category

    if not allow_type_fallback:
        return None
    if doc_type == "prescription":
        return "Prescription"
    if doc_type in {"lab", "lab_report"}:
        return "Lab Report"
    return None


def infer_report_category_from_fields(
    document_type: str,
    extracted_fields: dict[str, Any] | Any,
) -> str | None:
    """Infer a report category only when all extracted lab rows point to one explicit panel."""
    if str(document_type).strip().lower() not in {"lab", "lab_report"}:
        return None
    if isinstance(extracted_fields, dict):
        lab_results = extracted_fields.get("lab_results") or []
    else:
        lab_results = getattr(extracted_fields, "lab_results", None) or []

    panel_names: list[str] = []
    seen_folded: set[str] = set()
    for item in lab_results:
        raw_test = (
            item.get("test_name")
            if isinstance(item, dict)
            else getattr(item, "test_name", None)
        )
        raw_param = (
            item.get("parameter")
            if isinstance(item, dict)
            else getattr(item, "parameter", None)
        )
        cleaned = clean_label(raw_test)
        cleaned_param = clean_label(raw_param)
        if not cleaned:
            continue
        # Avoid treating a single analyte name repeated as test_name when parameter matches it.
        if len(lab_results) == 1 and cleaned_param and cleaned.casefold() == cleaned_param.casefold():
            continue
        folded = cleaned.casefold()
        if folded not in seen_folded:
            seen_folded.add(folded)
            panel_names.append(cleaned)

    if len(panel_names) == 1:
        return panel_names[0]
    if len(panel_names) == 2:
        return f"{panel_names[0]} & {panel_names[1]}"
    if len(panel_names) > 2:
        return f"{panel_names[0]} & {panel_names[1]}"
    return None


def _legacy_two_part_name(
    *,
    provider_name: Any = None,
    report_category: Any = None,
) -> str | None:
    provider = clean_label(provider_name)
    category = clean_label(report_category)
    if provider and category:
        if provider.casefold() == category.casefold():
            return provider[:MAX_DISPLAY_NAME_LENGTH].rstrip()
        return f"{provider} – {category}"[:MAX_DISPLAY_NAME_LENGTH].rstrip()
    if provider:
        return provider[:MAX_DISPLAY_NAME_LENGTH].rstrip()
    if category:
        return category[:MAX_DISPLAY_NAME_LENGTH].rstrip()
    return None


def generate_display_name(
    *,
    patient_name: Any = None,
    provider_name: Any = None,
    report_category: Any = None,
    document_type: str | None = None,
    fallback_file_name: str,
) -> str:
    """Build `Patient Name – Provider Name – Document Type` omitting unavailable parts."""
    patient = normalize_patient_name(patient_name)
    provider = clean_label(provider_name)
    raw_category = clean_label(report_category)

    # Without any patient, provider, or category metadata, never invent a label.
    if patient is None and provider is None and raw_category is None:
        return fallback_file_name

    doc_label = normalize_document_category(
        document_type,
        raw_category,
        provider_name=provider,
        allow_type_fallback=bool(document_type),
    )

    parts: list[str] = []
    seen_folded: set[str] = set()
    for part in (patient, provider, doc_label):
        if not part:
            continue
        folded = part.casefold()
        if folded in seen_folded:
            continue
        seen_folded.add(folded)
        parts.append(part)

    if not parts:
        return fallback_file_name
    return " – ".join(parts)[:MAX_DISPLAY_NAME_LENGTH].rstrip()


def resolve_document_display_name(
    document: dict[str, Any],
    *,
    profile_name: str | None = None,
) -> str:
    """Resolve display_name while upgrading filename/legacy fallbacks when extracted metadata exists."""
    file_name = sanitize_original_filename(document.get("file_name"), default="Unnamed document")
    explicit = clean_label(document.get("display_name"))
    extracted = document.get("extracted_data")
    doc_type = str(document.get("document_type") or "").strip().lower()

    if isinstance(extracted, dict) and extracted.get("display_name_edited") is True:
        return explicit or clean_label(extracted.get("display_name")) or file_name

    if isinstance(extracted, dict):
        fields = extracted.get("extracted_fields")
        has_extracted_content = bool(
            normalize_patient_name(extracted.get("patient_name"))
            or clean_label(extracted.get("provider_name"))
            or clean_label(extracted.get("report_category"))
            or (
                isinstance(fields, dict)
                and (fields.get("lab_results") or fields.get("medications"))
            )
        )
        if not has_extracted_content:
            return explicit or file_name

        extracted_patient = normalize_patient_name(extracted.get("patient_name"))
        effective_patient = extracted_patient or normalize_patient_name(profile_name)
        provider = clean_label(extracted.get("provider_name"))
        category = clean_label(extracted.get("report_category")) or infer_report_category_from_fields(
            doc_type,
            extracted.get("extracted_fields") or {},
        )
        legacy_name = _legacy_two_part_name(
            provider_name=provider,
            report_category=category,
        )
        extracted_display = clean_label(extracted.get("display_name"))

        # Preserve explicit custom display names that do not merely repeat filename or legacy auto-naming.
        if explicit and explicit.casefold() != file_name.casefold():
            matches_legacy = bool(legacy_name and explicit.casefold() == legacy_name.casefold())
            if not matches_legacy:
                return explicit

        # Wait: if explicit was missing and extracted_display was set manually on pre-migration DBs
        # (does not equal legacy_name or file_name), keep extracted_display too.
        if (
            not explicit
            and extracted_display
            and extracted_display.casefold() != file_name.casefold()
            and (not legacy_name or extracted_display.casefold() != legacy_name.casefold())
        ):
            return extracted_display

        return generate_display_name(
            patient_name=effective_patient,
            provider_name=provider,
            report_category=category,
            document_type=doc_type or None,
            fallback_file_name=file_name,
        )

    return explicit or file_name


def is_missing_display_name_column_error(exc: Exception) -> bool:
    """Return True when PostgREST reports medical_documents.display_name is not yet migrated."""
    code = getattr(exc, "code", None)
    message = str(exc).lower()
    return "display_name" in message and (
        code == "42703" or "does not exist" in message or "schema cache" in message
    )


def execute_with_optional_display_name(
    with_display_name: Callable[[], Any],
    without_display_name: Callable[[], Any],
) -> Any:
    """Run a query including display_name and fall back cleanly if the column is not migrated."""
    try:
        return with_display_name()
    except Exception as exc:
        if is_missing_display_name_column_error(exc):
            return without_display_name()
        raise
