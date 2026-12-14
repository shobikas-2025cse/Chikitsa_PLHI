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
    return None


def generate_display_name(
    *,
    provider_name: Any = None,
    report_category: Any = None,
    fallback_file_name: str,
) -> str:
    """Build a human-readable display name using provider -> category -> original filename."""
    provider = clean_label(provider_name)
    category = clean_label(report_category)

    if provider and category:
        if provider.casefold() == category.casefold():
            candidate = provider
        else:
            candidate = f"{provider} – {category}"
    elif provider:
        candidate = provider
    elif category:
        candidate = category
    else:
        return fallback_file_name

    return candidate[:MAX_DISPLAY_NAME_LENGTH].rstrip()


def resolve_document_display_name(document: dict[str, Any]) -> str:
    """Resolve display_name from column -> extracted_data -> provider/category -> original file_name."""
    explicit = clean_label(document.get("display_name"))
    if explicit:
        return explicit

    file_name = sanitize_original_filename(document.get("file_name"), default="Unnamed document")
    extracted = document.get("extracted_data")
    if isinstance(extracted, dict):
        extracted_display = clean_label(extracted.get("display_name"))
        if extracted_display:
            return extracted_display
        provider = extracted.get("provider_name")
        category = extracted.get("report_category") or infer_report_category_from_fields(
            str(document.get("document_type") or ""),
            extracted.get("extracted_fields") or {},
        )
        return generate_display_name(
            provider_name=provider,
            report_category=category,
            fallback_file_name=file_name,
        )

    return file_name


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
