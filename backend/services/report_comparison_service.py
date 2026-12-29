import calendar
import math
import re
import unicodedata
from datetime import date
from typing import Any
from uuid import UUID

from fastapi import HTTPException

from backend.services.analyte_normalization import (
    convert_analyte_measurement,
    normalize_analyte_identity,
    normalize_unit_token,
)
from backend.services.document_naming import (
    clean_label,
    execute_with_optional_display_name,
    normalize_patient_name,
    resolve_document_display_name,
)
from backend.services.health_profile_service import HealthProfileService, calculate_age_years
from backend.services.health_timeline_service import ID_BATCH_SIZE, _chunks, _fetch_all_pages
from backend.services.reference_range_service import (
    DATASET_POLICY_NOTE,
    DATASET_VERSION,
    resolve_reference_range,
)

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
    identity = normalize_analyte_identity(value if isinstance(value, str) else None)
    if identity.analyte_id == "unknown":
        return ""
    if identity.analyte_id.startswith("custom:"):
        return identity.analyte_id[len("custom:") :]
    return identity.analyte_id


def _round_metric(value: float | None) -> float | None:
    if value is None or not math.isfinite(value):
        return None
    if abs(value) < 1e-12:
        return 0.0
    return float(f"{value:.12g}")


def _classify_longitudinal_trend(
    points: list[tuple[int, float]],
    *,
    tolerance_percent: float = 0.0,
) -> str:
    """Classify numeric trajectory into increasing/decreasing/stable/fluctuating/insufficient_data."""
    if len(points) < 2:
        return "insufficient_data"

    tol = max(0.0, float(tolerance_percent))
    saw_up = False
    saw_down = False

    for idx in range(1, len(points)):
        prev_val = points[idx - 1][1]
        curr_val = points[idx][1]
        delta = curr_val - prev_val
        if abs(delta) < 1e-12:
            continue
        if tol > 0.0 and prev_val != 0.0:
            pct = (abs(delta) / abs(prev_val)) * 100.0
            if pct <= tol:
                continue
        if delta > 0:
            saw_up = True
        else:
            saw_down = True

    if not saw_up and not saw_down:
        return "stable"
    if saw_up and saw_down:
        return "fluctuating"
    return "increasing" if saw_up else "decreasing"


def _build_parameter_summary(
    *,
    component_name: str,
    trend: str,
    earliest_val: float | None,
    latest_val: float | None,
    earliest_date: str | None,
    latest_date: str | None,
    comparison_unit: str | None,
    overall_delta: float | None,
    overall_pct: float | None,
    unit_compatible: bool,
    present_count: int,
) -> str:
    if not unit_compatible:
        return (
            f"{component_name} has incompatible or missing units across selected reports; "
            "numeric change cannot be calculated safely."
        )
    if present_count < 2 or earliest_val is None or latest_val is None or overall_delta is None:
        return f"{component_name} does not have at least two comparable measurements across the selected reports."

    unit_suffix = f" {comparison_unit}" if comparison_unit else ""
    pct_part = ""
    if overall_pct is not None and overall_delta != 0:
        sign_pct = "+" if overall_pct > 0 else ""
        pct_part = f" ({sign_pct}{overall_pct:.1f}%)"

    if overall_delta > 0:
        direction_phrase = f"increased overall by +{overall_delta}{unit_suffix}{pct_part}"
    elif overall_delta < 0:
        direction_phrase = f"decreased overall by {overall_delta}{unit_suffix}{pct_part}"
    else:
        direction_phrase = f"remained unchanged overall ({earliest_val}{unit_suffix})"

    base = (
        f"{component_name} {direction_phrase} from {earliest_val}{unit_suffix} on {earliest_date} "
        f"to {latest_val}{unit_suffix} on {latest_date}."
    )
    if trend == "fluctuating":
        return f"{base} It fluctuated during the selected period."
    if trend == "stable" and overall_delta != 0:
        return f"{base} Changes remained within the configured stability tolerance."
    return base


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


_MONTH_RE = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")
_LAB_DOCUMENT_TYPES = {"lab", "lab_report"}


def _parse_month_bounds(value: str | None, label: str) -> tuple[date, date] | None:
    if value is None or not value.strip():
        return None
    match = _MONTH_RE.fullmatch(value.strip())
    if not match:
        raise HTTPException(
            status_code=422,
            detail=f"{label} must be in YYYY-MM format",
        )
    year, month = int(match.group(1)), int(match.group(2))
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last_day)


def _source(document: dict[str, Any], *, profile_name: str | None = None) -> dict[str, Any]:
    extracted = document.get("extracted_data")
    extracted_patient = (
        normalize_patient_name(extracted.get("patient_name"))
        if isinstance(extracted, dict)
        else None
    )
    patient_name = extracted_patient or normalize_patient_name(profile_name)
    return {
        "id": str(document["id"]),
        "profile_id": str(document.get("profile_id") or "") or None,
        "patient_name": patient_name,
        "file_name": document.get("file_name"),
        "display_name": resolve_document_display_name(document, profile_name=profile_name),
        "document_type": document.get("document_type"),
        "report_date": document.get("report_date"),
    }


class ReportComparisonService:
    @staticmethod
    def list_eligible_reports(
        supabase: Any,
        user_id: str,
        *,
        from_month: str | None = None,
        to_month: str | None = None,
        profile_id: UUID | None = None,
        document_type: str | None = None,
    ) -> dict[str, Any]:
        """List verified laboratory reports owned by the user matching optional month-range bounds."""
        from_bounds = _parse_month_bounds(from_month, "From Month")
        to_bounds = _parse_month_bounds(to_month, "To Month")
        if from_bounds and to_bounds and from_bounds[0] > to_bounds[1]:
            raise HTTPException(
                status_code=422,
                detail="From Month must not be later than To Month",
            )

        requested_type_raw = document_type.strip() if isinstance(document_type, str) else ""
        requested_type_folded = requested_type_raw.casefold()
        if requested_type_folded in {"", "all"}:
            requested_type_folded = ""
        elif requested_type_folded == "prescription":
            raise HTTPException(
                status_code=422,
                detail="Only laboratory reports can be compared",
            )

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
                target_profile_ids = [str(profile_id)]
            else:
                target_profile_ids = list(profile_names)

            if not target_profile_ids:
                return {
                    "reports": [],
                    "count": 0,
                    "from_month": from_month.strip() if isinstance(from_month, str) and from_month.strip() else None,
                    "to_month": to_month.strip() if isinstance(to_month, str) and to_month.strip() else None,
                    "excluded_missing_date_count": 0,
                    "total_verified_lab_reports": 0,
                }

            documents: list[dict[str, Any]] = []
            for profile_batch in _chunks(target_profile_ids, ID_BATCH_SIZE):
                documents.extend(
                    execute_with_optional_display_name(
                        lambda profile_batch=profile_batch: _fetch_all_pages(
                            lambda profile_batch=profile_batch: (
                                supabase.table("medical_documents")
                                .select(
                                    "id, profile_id, document_type, file_name, display_name, report_date, extraction_status, extracted_data",
                                    count="exact",
                                )
                                .in_("profile_id", profile_batch)
                            )
                        ),
                        lambda profile_batch=profile_batch: _fetch_all_pages(
                            lambda profile_batch=profile_batch: (
                                supabase.table("medical_documents")
                                .select(
                                    "id, profile_id, document_type, file_name, report_date, extraction_status, extracted_data",
                                    count="exact",
                                )
                                .in_("profile_id", profile_batch)
                            )
                        ),
                    )
                )

            lab_documents = [
                doc
                for doc in documents
                if doc.get("id") is not None
                and str(doc.get("document_type") or "").strip().casefold() in _LAB_DOCUMENT_TYPES
                and str(doc.get("extraction_status") or "").strip().casefold() != "rejected"
            ]

            verified_counts: dict[str, int] = {}
            lab_ids = [str(doc["id"]) for doc in lab_documents]
            for doc_batch in _chunks(lab_ids, ID_BATCH_SIZE):
                rows = _fetch_all_pages(
                    lambda doc_batch=doc_batch: (
                        supabase.table("health_records")
                        .select("id, document_id, verified", count="exact")
                        .in_("document_id", doc_batch)
                        .eq("verified", True)
                    )
                )
                for row in rows:
                    if row.get("verified") is True and row.get("document_id"):
                        did = str(row["document_id"])
                        verified_counts[did] = verified_counts.get(did, 0) + 1
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(
                status_code=502,
                detail="Unable to retrieve eligible comparison reports",
            ) from exc

        eligible_reports: list[dict[str, Any]] = []
        excluded_missing_date_count = 0
        total_verified_lab_reports = 0

        for doc in lab_documents:
            doc_id = str(doc["id"])
            verified_count = verified_counts.get(doc_id, 0)
            if verified_count <= 0:
                continue
            total_verified_lab_reports += 1

            raw_doc_type = str(doc.get("document_type") or "lab_report").strip()
            extracted = doc.get("extracted_data")
            report_category = (
                clean_label(extracted.get("report_category"))
                if isinstance(extracted, dict)
                else None
            )
            if requested_type_folded:
                matches_doc_type = raw_doc_type.casefold() == requested_type_folded
                matches_category = (
                    report_category is not None
                    and report_category.casefold() == requested_type_folded
                )
                if not matches_doc_type and not matches_category:
                    continue

            parsed_date = _report_date(doc.get("report_date"))
            if parsed_date is None:
                excluded_missing_date_count += 1
                continue

            if from_bounds and parsed_date < from_bounds[0]:
                continue
            if to_bounds and parsed_date > to_bounds[1]:
                continue

            pid = str(doc.get("profile_id") or "")
            profile_name = profile_names.get(pid)
            extracted_patient = (
                normalize_patient_name(extracted.get("patient_name"))
                if isinstance(extracted, dict)
                else None
            )
            patient_name = extracted_patient or normalize_patient_name(profile_name)
            display_name = resolve_document_display_name(doc, profile_name=profile_name)
            eligible_reports.append(
                {
                    "id": doc_id,
                    "profile_id": pid,
                    "profile_name": profile_name,
                    "patient_name": patient_name,
                    "file_name": doc.get("file_name") or "Unnamed document",
                    "display_name": display_name,
                    "document_type": raw_doc_type,
                    "report_category": report_category,
                    "report_date": parsed_date.isoformat(),
                    "verified_record_count": verified_count,
                }
            )

        # Preserve chronological ordering: oldest report first, newest report last.
        eligible_reports.sort(
            key=lambda item: (
                item["report_date"],
                str(item["display_name"]).casefold(),
                item["id"],
            )
        )

        return {
            "reports": eligible_reports,
            "count": len(eligible_reports),
            "from_month": from_month.strip() if isinstance(from_month, str) and from_month.strip() else None,
            "to_month": to_month.strip() if isinstance(to_month, str) and to_month.strip() else None,
            "excluded_missing_date_count": excluded_missing_date_count,
            "total_verified_lab_reports": total_verified_lab_reports,
        }

    @staticmethod
    def compare_multiple(
        supabase: Any,
        user_id: str,
        document_ids: list[UUID],
        *,
        profile_id: UUID | None = None,
        tolerance_percent: float = 0.0,
    ) -> dict[str, Any]:
        """Compare 2+ verified dated lab reports parameter-by-parameter for one owned profile."""
        unique_ids: list[str] = []
        seen_ids: set[str] = set()
        for doc_id in document_ids:
            sid = str(doc_id)
            if sid not in seen_ids:
                seen_ids.add(sid)
                unique_ids.append(sid)

        if len(unique_ids) < 2:
            raise HTTPException(
                status_code=422,
                detail="Select at least two distinct laboratory reports to compare.",
            )
        if tolerance_percent < 0 or tolerance_percent > 50:
            raise HTTPException(
                status_code=422,
                detail="tolerance_percent must be between 0 and 50.",
            )

        listed_profiles = HealthProfileService.list_profiles(
            supabase,
            user_id,
            include_archived=True,
        )["profiles"]
        profile_by_id = {str(item.id): item for item in listed_profiles}
        if not profile_by_id:
            raise HTTPException(status_code=404, detail="Document not found")

        if profile_id is not None and str(profile_id) not in profile_by_id:
            raise HTTPException(status_code=404, detail="Health profile not found")

        try:
            documents: list[dict[str, Any]] = []
            for profile_batch in _chunks(list(profile_by_id), ID_BATCH_SIZE):
                documents.extend(
                    execute_with_optional_display_name(
                        lambda profile_batch=profile_batch: _fetch_all_pages(
                            lambda profile_batch=profile_batch: (
                                supabase.table("medical_documents")
                                .select(
                                    "id, profile_id, document_type, file_name, display_name, report_date, extraction_status, extracted_data",
                                    count="exact",
                                )
                                .in_("profile_id", profile_batch)
                                .in_("id", unique_ids)
                            )
                        ),
                        lambda profile_batch=profile_batch: _fetch_all_pages(
                            lambda profile_batch=profile_batch: (
                                supabase.table("medical_documents")
                                .select(
                                    "id, profile_id, document_type, file_name, report_date, extraction_status, extracted_data",
                                    count="exact",
                                )
                                .in_("profile_id", profile_batch)
                                .in_("id", unique_ids)
                            )
                        ),
                    )
                )
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=502, detail="Unable to retrieve comparison documents") from exc

        doc_by_id = {str(row.get("id")): row for row in documents if row.get("id") is not None}
        if set(doc_by_id) != set(unique_ids):
            raise HTTPException(status_code=404, detail="Document not found")

        selected_docs = [doc_by_id[did] for did in unique_ids]
        doc_profile_ids = {str(doc.get("profile_id") or "") for doc in selected_docs}
        if len(doc_profile_ids) != 1:
            raise HTTPException(
                status_code=422,
                detail="All selected reports must belong to the same health profile.",
            )
        common_profile_id = next(iter(doc_profile_ids))
        if profile_id is not None and str(profile_id) != common_profile_id:
            raise HTTPException(
                status_code=422,
                detail="Selected reports do not belong to the active health profile.",
            )
        active_profile = profile_by_id.get(common_profile_id)
        if active_profile is None:
            raise HTTPException(status_code=404, detail="Health profile not found")

        for doc in selected_docs:
            if str(doc.get("document_type") or "").strip().casefold() not in _LAB_DOCUMENT_TYPES:
                raise HTTPException(status_code=422, detail="Only laboratory reports can be compared.")
            status_val = str(doc.get("extraction_status") or "").strip().casefold()
            if status_val == "rejected" or status_val in {"pending", "pending_extraction"}:
                raise HTTPException(
                    status_code=422,
                    detail="Only confirmed laboratory reports can be compared.",
                )
            if _report_date(doc.get("report_date")) is None:
                raise HTTPException(
                    status_code=422,
                    detail="All selected reports must have valid printed report dates.",
                )

        try:
            records = _fetch_all_pages(
                lambda: supabase.table("health_records")
                .select(
                    "id, document_id, test_name, value, unit, reference_min, reference_max, status, verified",
                    count="exact",
                )
                .in_("document_id", unique_ids)
                .eq("verified", True)
            )
        except Exception as exc:
            raise HTTPException(status_code=502, detail="Unable to retrieve comparison records") from exc

        verified_by_doc: dict[str, list[dict[str, Any]]] = {did: [] for did in unique_ids}
        for record in records:
            if record.get("verified") is not True:
                continue
            did = str(record.get("document_id") or "")
            if did in verified_by_doc:
                verified_by_doc[did].append(record)

        if any(len(verified_by_doc[did]) == 0 for did in unique_ids):
            raise HTTPException(
                status_code=422,
                detail="All selected reports must have confirmed verified laboratory records.",
            )

        # Sort reports chronologically oldest -> newest.
        ordered_docs = sorted(
            selected_docs,
            key=lambda d: (
                str(d.get("report_date") or ""),
                resolve_document_display_name(d, profile_name=active_profile.full_name).casefold(),
                str(d.get("id")),
            ),
        )
        ordered_summaries = [
            {
                **_source(doc, profile_name=active_profile.full_name),
                "verified_record_count": len(verified_by_doc[str(doc["id"])]),
            }
            for doc in ordered_docs
        ]

        # Group normalized parameters across all selected chronological reports.
        analyte_buckets: dict[str, dict[int, list[dict[str, Any]]]] = {}
        analyte_identities: dict[str, Any] = {}
        for doc_idx, doc in enumerate(ordered_docs):
            did = str(doc["id"])
            for record in verified_by_doc[did]:
                raw_name = record.get("test_name")
                identity = normalize_analyte_identity(
                    raw_name if isinstance(raw_name, str) else None
                )
                if identity.analyte_id == "unknown":
                    continue
                analyte_identities.setdefault(identity.analyte_id, identity)
                analyte_buckets.setdefault(identity.analyte_id, {}).setdefault(doc_idx, []).append(
                    record
                )

        parameter_rows: list[dict[str, Any]] = []
        for analyte_id, per_doc_records in analyte_buckets.items():
            identity = analyte_identities[analyte_id]
            original_names: list[str] = []
            seen_names: set[str] = set()
            for doc_idx in range(len(ordered_docs)):
                for rec in per_doc_records.get(doc_idx, []):
                    nm = clean_label(rec.get("test_name"))
                    if nm and nm not in seen_names:
                        seen_names.add(nm)
                        original_names.append(nm)

            # Determine target unit for cross-report numeric comparison.
            single_units: list[str] = []
            for doc_idx in range(len(ordered_docs)):
                recs = per_doc_records.get(doc_idx, [])
                if len(recs) == 1:
                    raw_u = clean_label(recs[0].get("unit"))
                    if raw_u:
                        single_units.append(raw_u)
            target_unit: str | None = identity.canonical_unit or (single_units[0] if single_units else None)

            cells: list[dict[str, Any]] = []
            compatible_points: list[tuple[int, float]] = []
            unit_compatible = True
            unit_conversion_applied = False
            has_ambiguous = False
            printed_ranges_seen: set[tuple[float | None, float | None, str | None]] = set()
            warnings: list[str] = []

            for doc_idx, doc in enumerate(ordered_docs):
                did = str(doc["id"])
                rep_date = str(doc.get("report_date") or "")
                recs = per_doc_records.get(doc_idx, [])

                if not recs:
                    cells.append(
                        {
                            "document_id": did,
                            "report_date": rep_date,
                            "present": False,
                            "raw_value": None,
                            "raw_unit": None,
                            "normalized_value": None,
                            "comparison_unit": target_unit,
                            "converted": False,
                            "duplicate_count": 0,
                            "ambiguous": False,
                            "consecutive_delta": None,
                            "consecutive_pct": None,
                            "reference_min": None,
                            "reference_max": None,
                            "reference_unit": None,
                            "reference_source_type": "unavailable",
                            "reference_source_label": "Not recorded",
                            "reference_source_reference": None,
                            "reference_version": None,
                            "reference_status": "unavailable",
                            "reference_status_label": "Not recorded",
                            "reference_reason": None,
                            "original_test_name": None,
                            "recorded_status": None,
                        }
                    )
                    continue

                if len(recs) > 1:
                    has_ambiguous = True
                    warnings.append(
                        f"Multiple results matched '{identity.display_name}' on {rep_date}; values were not combined."
                    )
                    cells.append(
                        {
                            "document_id": did,
                            "report_date": rep_date,
                            "present": True,
                            "raw_value": ", ".join(str(r.get("value")) for r in recs),
                            "raw_unit": clean_label(recs[0].get("unit")),
                            "normalized_value": None,
                            "comparison_unit": target_unit,
                            "converted": False,
                            "duplicate_count": len(recs),
                            "ambiguous": True,
                            "consecutive_delta": None,
                            "consecutive_pct": None,
                            "reference_min": None,
                            "reference_max": None,
                            "reference_unit": None,
                            "reference_source_type": "unavailable",
                            "reference_source_label": "Duplicate entries — review required",
                            "reference_source_reference": None,
                            "reference_version": None,
                            "reference_status": "unavailable",
                            "reference_status_label": "Needs review",
                            "reference_reason": "Duplicate entries in this report.",
                            "original_test_name": clean_label(recs[0].get("test_name")),
                            "recorded_status": clean_label(recs[0].get("status")),
                        }
                    )
                    continue

                rec = recs[0]
                raw_val = _number(rec.get("value"))
                raw_unit = clean_label(rec.get("unit"))
                ref_min = _number(rec.get("reference_min"))
                ref_max = _number(rec.get("reference_max"))

                conv = convert_analyte_measurement(
                    analyte_id,
                    raw_val,
                    raw_unit,
                    target_unit,
                )
                if not conv.compatible:
                    unit_compatible = False
                    if conv.reason:
                        warnings.append(f"{rep_date}: {conv.reason}")
                else:
                    if conv.converted:
                        unit_conversion_applied = True
                    if target_unit is None and conv.unit:
                        target_unit = conv.unit
                    if conv.value is not None:
                        compatible_points.append((doc_idx, conv.value))

                if ref_min is not None or ref_max is not None:
                    printed_ranges_seen.add((ref_min, ref_max, normalize_unit_token(raw_unit)))

                resolved_range = resolve_reference_range(
                    analyte_id=analyte_id,
                    measured_value=raw_val,
                    measured_unit=raw_unit,
                    report_reference_min=ref_min,
                    report_reference_max=ref_max,
                    report_date=rep_date,
                    patient_dob=active_profile.date_of_birth,
                    patient_sex_category=active_profile.sex_category,
                    pregnancy_status=active_profile.pregnancy_status,
                )

                cells.append(
                    {
                        "document_id": did,
                        "report_date": rep_date,
                        "present": True,
                        "raw_value": rec.get("value"),
                        "raw_unit": raw_unit,
                        "normalized_value": conv.value if conv.compatible else None,
                        "comparison_unit": conv.unit if conv.compatible else raw_unit,
                        "converted": conv.converted,
                        "duplicate_count": 1,
                        "ambiguous": False,
                        "consecutive_delta": None,
                        "consecutive_pct": None,
                        "reference_min": resolved_range.reference_min,
                        "reference_max": resolved_range.reference_max,
                        "reference_unit": resolved_range.unit,
                        "reference_source_type": resolved_range.source_type,
                        "reference_source_label": resolved_range.source_label,
                        "reference_source_reference": resolved_range.source_reference,
                        "reference_version": resolved_range.version_date,
                        "reference_status": resolved_range.status,
                        "reference_status_label": resolved_range.status_label,
                        "reference_reason": resolved_range.reason,
                        "original_test_name": clean_label(rec.get("test_name")),
                        "recorded_status": clean_label(rec.get("status")),
                    }
                )

            # Fill consecutive deltas strictly across ordered compatible points (without skipping incompatibilities).
            if unit_compatible and not has_ambiguous and len(compatible_points) >= 2:
                for pt_idx in range(1, len(compatible_points)):
                    prev_cell_idx, prev_val = compatible_points[pt_idx - 1]
                    curr_cell_idx, curr_val = compatible_points[pt_idx]
                    delta = _round_metric(curr_val - prev_val)
                    pct = (
                        _round_metric((delta / abs(prev_val)) * 100.0)
                        if delta is not None and prev_val != 0.0
                        else None
                    )
                    cells[curr_cell_idx]["consecutive_delta"] = delta
                    cells[curr_cell_idx]["consecutive_pct"] = pct

                earliest_idx, earliest_val = compatible_points[0]
                latest_idx, latest_val = compatible_points[-1]
                overall_delta = _round_metric(latest_val - earliest_val)
                overall_pct = (
                    _round_metric((overall_delta / abs(earliest_val)) * 100.0)
                    if overall_delta is not None and earliest_val != 0.0
                    else None
                )
                if earliest_val == 0.0 and overall_delta != 0:
                    warnings.append(
                        "Baseline value is 0; percentage change is not mathematically defined."
                    )
                trend = _classify_longitudinal_trend(
                    compatible_points,
                    tolerance_percent=tolerance_percent,
                )
                direction = (
                    "increased"
                    if overall_delta is not None and overall_delta > 0
                    else "decreased"
                    if overall_delta is not None and overall_delta < 0
                    else "unchanged"
                )
                earliest_date = ordered_docs[earliest_idx].get("report_date")
                latest_date = ordered_docs[latest_idx].get("report_date")
            else:
                earliest_val = latest_val = overall_delta = overall_pct = None
                earliest_date = latest_date = None
                trend = "insufficient_data"
                direction = "unavailable"
                if not unit_compatible:
                    warnings.append(
                        "Units differ across reports and cannot be validly converted; values are shown in their original units."
                    )

            reference_range_changed = len(printed_ranges_seen) > 1
            if reference_range_changed:
                warnings.append(
                    "Different laboratories or report dates provided different reference intervals; each result is evaluated against its own report interval."
                )

            summary_text = _build_parameter_summary(
                component_name=identity.display_name,
                trend=trend,
                earliest_val=earliest_val,
                latest_val=latest_val,
                earliest_date=earliest_date,
                latest_date=latest_date,
                comparison_unit=target_unit,
                overall_delta=overall_delta,
                overall_pct=overall_pct,
                unit_compatible=unit_compatible and not has_ambiguous,
                present_count=len(compatible_points),
            )

            parameter_rows.append(
                {
                    "analyte_id": analyte_id,
                    "component_name": identity.display_name,
                    "original_test_names": original_names,
                    "comparison_unit": target_unit,
                    "unit_compatible": unit_compatible,
                    "unit_conversion_applied": unit_conversion_applied,
                    "present_report_count": sum(1 for c in cells if c["present"]),
                    "cells": cells,
                    "overall_delta": overall_delta,
                    "overall_percentage_change": overall_pct,
                    "direction": direction,
                    "trend": trend,
                    "reference_range_changed": reference_range_changed,
                    "warnings": list(dict.fromkeys(warnings)),
                    "summary_text": summary_text,
                }
            )

        parameter_rows.sort(key=lambda row: str(row["component_name"]).casefold())
        patient_age_latest = calculate_age_years(
            active_profile.date_of_birth,
            as_of=_report_date(ordered_docs[-1].get("report_date")),
        )
        return {
            "profile": {
                "id": str(active_profile.id),
                "full_name": active_profile.full_name,
                "relationship": active_profile.relationship,
                "date_of_birth": active_profile.date_of_birth.isoformat()
                if active_profile.date_of_birth
                else None,
                "age_years_at_latest_report": patient_age_latest,
                "sex_category": active_profile.sex_category,
                "pregnancy_status": active_profile.pregnancy_status,
            },
            "reports": ordered_summaries,
            "report_count": len(ordered_summaries),
            "parameters": parameter_rows,
            "parameter_count": len(parameter_rows),
            "tolerance_percent": tolerance_percent,
            "reference_dataset_version": DATASET_VERSION,
            "reference_dataset_policy_note": DATASET_POLICY_NOTE,
        }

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
                .select("id, full_name", count="exact")
                .eq("user_id", user_id)
            )
            profile_names = {
                str(row["id"]): row.get("full_name")
                for row in profiles
                if row.get("id")
            }
            profile_ids = list(profile_names)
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
            "previous_document": _source(
                previous_document,
                profile_name=profile_names.get(str(previous_document.get("profile_id"))),
            ),
            "latest_document": _source(
                latest_document,
                profile_name=profile_names.get(str(latest_document.get("profile_id"))),
            ),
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
