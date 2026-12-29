"""Medically reviewed, versioned laboratory reference range resolution.

Priority order:
1. Original laboratory-printed reference range from the report record.
2. Medically reviewed and versioned reference interval dataset matched by
   analyte identity, unit compatibility, patient age (computed at report date),
   sex category, and explicit clinical condition (e.g. pregnancy trimester).
3. Explicit "Reference range unavailable" status without fabricating bounds.

Note: Diagnostic thresholds (such as WHO haemoglobin cutoffs for diagnosing
anaemia) are NOT laboratory reference intervals and are never used here as
reference ranges.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Literal

from backend.services.analyte_normalization import convert_analyte_measurement
from backend.services.health_profile_service import calculate_age_years

DATASET_VERSION = "2026.12.1"
DATASET_POLICY_NOTE = (
    "Laboratory reference intervals reflect 95% healthy population distribution bounds "
    "from published clinical laboratory standards and are distinct from WHO diagnostic "
    "cutoffs (such as WHO anaemia thresholds)."
)

ReferenceSourceType = Literal[
    "laboratory_report",
    "medically_reviewed_fallback",
    "unavailable",
]
ReferenceStatusType = Literal["below", "within", "above", "unavailable"]


@dataclass(frozen=True)
class ClinicalReferenceInterval:
    analyte_id: str
    display_name: str
    min_value: float
    max_value: float
    unit: str
    age_group: str
    age_min_years: float
    age_max_years: float | None
    sex_category: Literal["all", "female", "male"]
    clinical_condition: str
    source_organization: str
    source_reference: str
    version_date: str
    review_status: Literal["medically_reviewed", "draft"]


@dataclass(frozen=True)
class ResolvedReferenceRange:
    reference_min: float | None
    reference_max: float | None
    unit: str | None
    source_type: ReferenceSourceType
    source_label: str
    source_reference: str | None
    version_date: str | None
    status: ReferenceStatusType
    status_label: str
    reason: str | None = None
    requires_age: bool = False
    requires_sex: bool = False


# Version-controlled, medically reviewed fallback laboratory reference intervals.
# Only rows with review_status == "medically_reviewed" are eligible in production.
CLINICAL_REFERENCE_RANGES: tuple[ClinicalReferenceInterval, ...] = (
    # --- Haemoglobin (Nelson Pediatrics & ABIM / Mayo Adult Lab Reference Intervals) ---
    ClinicalReferenceInterval(
        analyte_id="hemoglobin",
        display_name="Haemoglobin",
        min_value=11.0,
        max_value=14.0,
        unit="g/dL",
        age_group="child_1_to_5",
        age_min_years=1,
        age_max_years=5,
        sex_category="all",
        clinical_condition="general",
        source_organization="Nelson Textbook of Pediatrics / AAP Reference Intervals",
        source_reference="Pediatric Hematology Reference Intervals (1–5 years)",
        version_date="2025-01-01",
        review_status="medically_reviewed",
    ),
    ClinicalReferenceInterval(
        analyte_id="hemoglobin",
        display_name="Haemoglobin",
        min_value=11.5,
        max_value=15.5,
        unit="g/dL",
        age_group="child_6_to_11",
        age_min_years=6,
        age_max_years=11,
        sex_category="all",
        clinical_condition="general",
        source_organization="Nelson Textbook of Pediatrics / AAP Reference Intervals",
        source_reference="Pediatric Hematology Reference Intervals (6–11 years)",
        version_date="2025-01-01",
        review_status="medically_reviewed",
    ),
    ClinicalReferenceInterval(
        analyte_id="hemoglobin",
        display_name="Haemoglobin",
        min_value=12.0,
        max_value=16.0,
        unit="g/dL",
        age_group="adolescent_12_to_17_female",
        age_min_years=12,
        age_max_years=17,
        sex_category="female",
        clinical_condition="general",
        source_organization="Nelson Textbook of Pediatrics / AAP Reference Intervals",
        source_reference="Adolescent Female Hematology Reference Intervals (12–17 years)",
        version_date="2025-01-01",
        review_status="medically_reviewed",
    ),
    ClinicalReferenceInterval(
        analyte_id="hemoglobin",
        display_name="Haemoglobin",
        min_value=13.0,
        max_value=16.0,
        unit="g/dL",
        age_group="adolescent_12_to_17_male",
        age_min_years=12,
        age_max_years=17,
        sex_category="male",
        clinical_condition="general",
        source_organization="Nelson Textbook of Pediatrics / AAP Reference Intervals",
        source_reference="Adolescent Male Hematology Reference Intervals (12–17 years)",
        version_date="2025-01-01",
        review_status="medically_reviewed",
    ),
    ClinicalReferenceInterval(
        analyte_id="hemoglobin",
        display_name="Haemoglobin",
        min_value=12.0,
        max_value=16.0,
        unit="g/dL",
        age_group="adult",
        age_min_years=18,
        age_max_years=None,
        sex_category="female",
        clinical_condition="general",
        source_organization="ABIM Laboratory Reference Ranges",
        source_reference="ABIM Complete Blood Count Reference Ranges (Adult Female)",
        version_date="2025-01-01",
        review_status="medically_reviewed",
    ),
    ClinicalReferenceInterval(
        analyte_id="hemoglobin",
        display_name="Haemoglobin",
        min_value=13.5,
        max_value=17.5,
        unit="g/dL",
        age_group="adult",
        age_min_years=18,
        age_max_years=None,
        sex_category="male",
        clinical_condition="general",
        source_organization="ABIM Laboratory Reference Ranges",
        source_reference="ABIM Complete Blood Count Reference Ranges (Adult Male)",
        version_date="2025-01-01",
        review_status="medically_reviewed",
    ),
    ClinicalReferenceInterval(
        analyte_id="hemoglobin",
        display_name="Haemoglobin",
        min_value=11.0,
        max_value=14.3,
        unit="g/dL",
        age_group="adult",
        age_min_years=18,
        age_max_years=None,
        sex_category="female",
        clinical_condition="pregnant_trimester_1",
        source_organization="ACOG / Mayo Clinic Obstetrics Reference Intervals",
        source_reference="Pregnancy First Trimester Laboratory Reference Interval",
        version_date="2025-01-01",
        review_status="medically_reviewed",
    ),
    ClinicalReferenceInterval(
        analyte_id="hemoglobin",
        display_name="Haemoglobin",
        min_value=9.7,
        max_value=14.8,
        unit="g/dL",
        age_group="adult",
        age_min_years=18,
        age_max_years=None,
        sex_category="female",
        clinical_condition="pregnant_trimester_2",
        source_organization="ACOG / Mayo Clinic Obstetrics Reference Intervals",
        source_reference="Pregnancy Second Trimester Laboratory Reference Interval",
        version_date="2025-01-01",
        review_status="medically_reviewed",
    ),
    ClinicalReferenceInterval(
        analyte_id="hemoglobin",
        display_name="Haemoglobin",
        min_value=9.5,
        max_value=15.0,
        unit="g/dL",
        age_group="adult",
        age_min_years=18,
        age_max_years=None,
        sex_category="female",
        clinical_condition="pregnant_trimester_3",
        source_organization="ACOG / Mayo Clinic Obstetrics Reference Intervals",
        source_reference="Pregnancy Third Trimester Laboratory Reference Interval",
        version_date="2025-01-01",
        review_status="medically_reviewed",
    ),
    # --- WBC Count ---
    ClinicalReferenceInterval(
        analyte_id="wbc_count",
        display_name="WBC Count",
        min_value=5000.0,
        max_value=15500.0,
        unit="cells/cu mm",
        age_group="child_1_to_11",
        age_min_years=1,
        age_max_years=11,
        sex_category="all",
        clinical_condition="general",
        source_organization="Nelson Textbook of Pediatrics / AAP Reference Intervals",
        source_reference="Pediatric WBC Reference Interval (1–11 years)",
        version_date="2025-01-01",
        review_status="medically_reviewed",
    ),
    ClinicalReferenceInterval(
        analyte_id="wbc_count",
        display_name="WBC Count",
        min_value=4500.0,
        max_value=11000.0,
        unit="cells/cu mm",
        age_group="adolescent_and_adult",
        age_min_years=12,
        age_max_years=None,
        sex_category="all",
        clinical_condition="general",
        source_organization="ABIM Laboratory Reference Ranges",
        source_reference="ABIM Leukocyte Count Reference Range",
        version_date="2025-01-01",
        review_status="medically_reviewed",
    ),
    # --- Platelet Count ---
    ClinicalReferenceInterval(
        analyte_id="platelet_count",
        display_name="Platelet Count",
        min_value=150000.0,
        max_value=450000.0,
        unit="cells/cu mm",
        age_group="child_1_to_17",
        age_min_years=1,
        age_max_years=17,
        sex_category="all",
        clinical_condition="general",
        source_organization="Nelson Textbook of Pediatrics / AAP Reference Intervals",
        source_reference="Pediatric Platelet Reference Interval",
        version_date="2025-01-01",
        review_status="medically_reviewed",
    ),
    ClinicalReferenceInterval(
        analyte_id="platelet_count",
        display_name="Platelet Count",
        min_value=150000.0,
        max_value=450000.0,
        unit="cells/cu mm",
        age_group="adult",
        age_min_years=18,
        age_max_years=None,
        sex_category="all",
        clinical_condition="general",
        source_organization="ABIM Laboratory Reference Ranges",
        source_reference="ABIM Platelet Count Reference Range",
        version_date="2025-01-01",
        review_status="medically_reviewed",
    ),
    # --- RBC Count ---
    ClinicalReferenceInterval(
        analyte_id="rbc_count",
        display_name="RBC Count",
        min_value=4.0,
        max_value=5.2,
        unit="million/cu mm",
        age_group="child_1_to_17",
        age_min_years=1,
        age_max_years=17,
        sex_category="all",
        clinical_condition="general",
        source_organization="Nelson Textbook of Pediatrics / AAP Reference Intervals",
        source_reference="Pediatric Erythrocyte Count Reference Interval",
        version_date="2025-01-01",
        review_status="medically_reviewed",
    ),
    ClinicalReferenceInterval(
        analyte_id="rbc_count",
        display_name="RBC Count",
        min_value=4.2,
        max_value=5.4,
        unit="million/cu mm",
        age_group="adult",
        age_min_years=18,
        age_max_years=None,
        sex_category="female",
        clinical_condition="general",
        source_organization="ABIM Laboratory Reference Ranges",
        source_reference="ABIM Erythrocyte Count (Adult Female)",
        version_date="2025-01-01",
        review_status="medically_reviewed",
    ),
    ClinicalReferenceInterval(
        analyte_id="rbc_count",
        display_name="RBC Count",
        min_value=4.7,
        max_value=6.1,
        unit="million/cu mm",
        age_group="adult",
        age_min_years=18,
        age_max_years=None,
        sex_category="male",
        clinical_condition="general",
        source_organization="ABIM Laboratory Reference Ranges",
        source_reference="ABIM Erythrocyte Count (Adult Male)",
        version_date="2025-01-01",
        review_status="medically_reviewed",
    ),
    # --- MCV ---
    ClinicalReferenceInterval(
        analyte_id="mcv",
        display_name="Mean Corpuscular Volume (MCV)",
        min_value=75.0,
        max_value=87.0,
        unit="fL",
        age_group="child_1_to_11",
        age_min_years=1,
        age_max_years=11,
        sex_category="all",
        clinical_condition="general",
        source_organization="Nelson Textbook of Pediatrics / AAP Reference Intervals",
        source_reference="Pediatric MCV Reference Interval",
        version_date="2025-01-01",
        review_status="medically_reviewed",
    ),
    ClinicalReferenceInterval(
        analyte_id="mcv",
        display_name="Mean Corpuscular Volume (MCV)",
        min_value=80.0,
        max_value=100.0,
        unit="fL",
        age_group="adolescent_and_adult",
        age_min_years=12,
        age_max_years=None,
        sex_category="all",
        clinical_condition="general",
        source_organization="ABIM Laboratory Reference Ranges",
        source_reference="ABIM Mean Corpuscular Volume Reference Range",
        version_date="2025-01-01",
        review_status="medically_reviewed",
    ),
    # --- Serum Creatinine ---
    ClinicalReferenceInterval(
        analyte_id="creatinine",
        display_name="Serum Creatinine",
        min_value=0.3,
        max_value=0.7,
        unit="mg/dL",
        age_group="child_1_to_11",
        age_min_years=1,
        age_max_years=11,
        sex_category="all",
        clinical_condition="general",
        source_organization="CALIPER / Nelson Pediatric Reference Intervals",
        source_reference="Pediatric Serum Creatinine Reference Interval",
        version_date="2025-01-01",
        review_status="medically_reviewed",
    ),
    ClinicalReferenceInterval(
        analyte_id="creatinine",
        display_name="Serum Creatinine",
        min_value=0.59,
        max_value=1.04,
        unit="mg/dL",
        age_group="adult",
        age_min_years=18,
        age_max_years=None,
        sex_category="female",
        clinical_condition="general",
        source_organization="Mayo Clinic Laboratories",
        source_reference="Adult Female Serum Creatinine Reference Interval",
        version_date="2025-01-01",
        review_status="medically_reviewed",
    ),
    ClinicalReferenceInterval(
        analyte_id="creatinine",
        display_name="Serum Creatinine",
        min_value=0.74,
        max_value=1.35,
        unit="mg/dL",
        age_group="adult",
        age_min_years=18,
        age_max_years=None,
        sex_category="male",
        clinical_condition="general",
        source_organization="Mayo Clinic Laboratories",
        source_reference="Adult Male Serum Creatinine Reference Interval",
        version_date="2025-01-01",
        review_status="medically_reviewed",
    ),
    # --- Fasting Blood Glucose ---
    ClinicalReferenceInterval(
        analyte_id="glucose_fasting",
        display_name="Fasting Blood Glucose",
        min_value=70.0,
        max_value=99.0,
        unit="mg/dL",
        age_group="child_and_adult",
        age_min_years=1,
        age_max_years=None,
        sex_category="all",
        clinical_condition="general",
        source_organization="ABIM Laboratory Reference Ranges",
        source_reference="ABIM Fasting Plasma Glucose Reference Interval",
        version_date="2025-01-01",
        review_status="medically_reviewed",
    ),
)

_STATUS_LABELS: dict[ReferenceStatusType, str] = {
    "below": "Below reference range",
    "within": "Within reference range",
    "above": "Above reference range",
    "unavailable": "Reference range unavailable",
}


def classify_measurement_status(
    value: float | None,
    ref_min: float | None,
    ref_max: float | None,
) -> tuple[ReferenceStatusType, str]:
    """Classify a numeric measurement against bounds without diagnostic claims."""
    if value is None or (ref_min is None and ref_max is None):
        return "unavailable", _STATUS_LABELS["unavailable"]
    if ref_min is not None and value < ref_min:
        return "below", _STATUS_LABELS["below"]
    if ref_max is not None and value > ref_max:
        return "above", _STATUS_LABELS["above"]
    return "within", _STATUS_LABELS["within"]


def resolve_reference_range(
    *,
    analyte_id: str,
    measured_value: float | None,
    measured_unit: str | None,
    report_reference_min: float | None = None,
    report_reference_max: float | None = None,
    report_date: date | str | None = None,
    patient_dob: date | str | None = None,
    patient_sex_category: str | None = None,
    pregnancy_status: str | None = None,
    catalog: tuple[ClinicalReferenceInterval, ...] = CLINICAL_REFERENCE_RANGES,
) -> ResolvedReferenceRange:
    """Resolve the active reference interval strictly following Priority 1 -> 2 -> 3."""
    # Priority 1: Original printed laboratory range on the source report.
    if report_reference_min is not None or report_reference_max is not None:
        status, status_label = classify_measurement_status(
            measured_value,
            report_reference_min,
            report_reference_max,
        )
        return ResolvedReferenceRange(
            reference_min=report_reference_min,
            reference_max=report_reference_max,
            unit=measured_unit,
            source_type="laboratory_report",
            source_label="Printed on source laboratory report",
            source_reference="Source laboratory report",
            version_date=report_date.isoformat() if isinstance(report_date, date) else report_date,
            status=status,
            status_label=status_label,
        )

    # Priority 2: Medically reviewed, demographic-matched reference dataset.
    reviewed_for_analyte = [
        item
        for item in catalog
        if item.analyte_id == analyte_id and item.review_status == "medically_reviewed"
    ]
    if not reviewed_for_analyte:
        return ResolvedReferenceRange(
            reference_min=None,
            reference_max=None,
            unit=measured_unit,
            source_type="unavailable",
            source_label="Reference range unavailable",
            source_reference=None,
            version_date=None,
            status="unavailable",
            status_label=_STATUS_LABELS["unavailable"],
            reason="No report-printed range or reviewed fallback interval is configured for this parameter.",
        )

    as_of_date: date | None = None
    if isinstance(report_date, date):
        as_of_date = report_date
    elif isinstance(report_date, str) and report_date.strip():
        try:
            as_of_date = date.fromisoformat(report_date.strip()[:10])
        except ValueError:
            as_of_date = None

    age_years = calculate_age_years(patient_dob, as_of=as_of_date)
    if age_years is None:
        return ResolvedReferenceRange(
            reference_min=None,
            reference_max=None,
            unit=measured_unit,
            source_type="unavailable",
            source_label="Reference range unavailable",
            source_reference=None,
            version_date=None,
            status="unavailable",
            status_label=_STATUS_LABELS["unavailable"],
            reason="Patient date of birth is unavailable; age-appropriate reference interval cannot be reliably selected.",
            requires_age=True,
        )

    age_matches = [
        item
        for item in reviewed_for_analyte
        if age_years >= item.age_min_years
        and (item.age_max_years is None or age_years <= item.age_max_years)
    ]
    if not age_matches:
        return ResolvedReferenceRange(
            reference_min=None,
            reference_max=None,
            unit=measured_unit,
            source_type="unavailable",
            source_label="Reference range unavailable",
            source_reference=None,
            version_date=None,
            status="unavailable",
            status_label=_STATUS_LABELS["unavailable"],
            reason=f"No medically reviewed reference interval covers age {age_years}.",
        )

    normalized_sex = (patient_sex_category or "").strip().lower()
    has_sex_specific = any(item.sex_category != "all" for item in age_matches)
    if has_sex_specific and normalized_sex not in {"female", "male"}:
        return ResolvedReferenceRange(
            reference_min=None,
            reference_max=None,
            unit=measured_unit,
            source_type="unavailable",
            source_label="Reference range unavailable",
            source_reference=None,
            version_date=None,
            status="unavailable",
            status_label=_STATUS_LABELS["unavailable"],
            reason="Patient sex category is unavailable; sex-stratified fallback interval cannot be reliably selected.",
            requires_sex=True,
        )

    sex_matches = [
        item
        for item in age_matches
        if item.sex_category == "all" or item.sex_category == normalized_sex
    ]
    if not sex_matches:
        return ResolvedReferenceRange(
            reference_min=None,
            reference_max=None,
            unit=measured_unit,
            source_type="unavailable",
            source_label="Reference range unavailable",
            source_reference=None,
            version_date=None,
            status="unavailable",
            status_label=_STATUS_LABELS["unavailable"],
            reason="No demographic-matched reference interval was found.",
        )

    normalized_condition = (pregnancy_status or "general").strip().lower()
    condition_specific = [
        item for item in sex_matches if item.clinical_condition == normalized_condition
    ]
    chosen = (
        condition_specific[0]
        if condition_specific
        else next(
            (item for item in sex_matches if item.clinical_condition == "general"),
            sex_matches[0],
        )
    )

    # Convert fallback bounds into the measurement's unit when a validated conversion exists.
    conv_min = convert_analyte_measurement(
        analyte_id,
        chosen.min_value,
        chosen.unit,
        measured_unit or chosen.unit,
    )
    conv_max = convert_analyte_measurement(
        analyte_id,
        chosen.max_value,
        chosen.unit,
        measured_unit or chosen.unit,
    )
    if not conv_min.compatible or not conv_max.compatible:
        return ResolvedReferenceRange(
            reference_min=None,
            reference_max=None,
            unit=measured_unit,
            source_type="unavailable",
            source_label="Reference range unavailable",
            source_reference=None,
            version_date=None,
            status="unavailable",
            status_label=_STATUS_LABELS["unavailable"],
            reason=(
                f"Fallback reference unit '{chosen.unit}' is incompatible with "
                f"measured unit '{measured_unit or 'missing'}'."
            ),
        )

    status, status_label = classify_measurement_status(
        measured_value,
        conv_min.value,
        conv_max.value,
    )
    return ResolvedReferenceRange(
        reference_min=conv_min.value,
        reference_max=conv_max.value,
        unit=conv_min.unit,
        source_type="medically_reviewed_fallback",
        source_label=f"{chosen.source_organization} ({chosen.age_group})",
        source_reference=chosen.source_reference,
        version_date=chosen.version_date,
        status=status,
        status_label=status_label,
    )
