"""Strict Pydantic schemas for the AI Doctor Brief Generator module."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

EvidenceOrigin = Literal[
    "patient_reported",
    "clinician_documented",
    "extracted_document",
    "ai_observation",
]

DOCTOR_BRIEF_DISCLAIMER = (
    "This Doctor Brief is an AI-generated summary of available user-uploaded and user-reported "
    "records in Chikitsa. It is NOT a certified diagnosis, prescription, or official clinician report, "
    "and does not replace professional medical evaluation."
)


class DoctorBriefGenerateRequest(BaseModel):
    """Request to retrieve and analyse patient history into a new Doctor Brief version."""

    model_config = ConfigDict(extra="forbid")

    profile_id: UUID | None = None


class DoctorBriefApproveRequest(BaseModel):
    """Patient review & approval request, optionally saving consultation notes."""

    model_config = ConfigDict(extra="forbid")

    patient_consultation_notes: str | None = Field(default=None, max_length=4000)


class SourceRecordReference(BaseModel):
    """Traceable reference back to an actual stored Chikitsa record."""

    ref_id: str
    record_kind: Literal[
        "document",
        "extraction",
        "timeline_event",
        "symptom_log",
        "reminder",
        "alert",
        "previous_brief",
    ]
    document_type: str | None = None
    event_date: str | None = None
    uploaded_at: str | None = None
    verification_status: str
    evidence_origin: EvidenceOrigin
    title_or_label: str


class WorkflowStageRecord(BaseModel):
    """Execution status of a real backend workflow stage (never fabricated)."""

    stage: str
    status: Literal["completed", "skipped", "failed"]
    detail: str


class CitedStatement(BaseModel):
    """Factual medical history statement with verifiable record citations."""

    statement: str
    date: str | None = None
    evidence_origin: EvidenceOrigin
    source_ref_ids: list[str] = Field(default_factory=list)


class PatientOverviewSection(BaseModel):
    """Section 1: Patient Overview."""

    patient_context: str
    generated_on: str
    period_covered: str
    records_count_by_type: dict[str, int] = Field(default_factory=dict)
    missing_information: list[str] = Field(default_factory=list)


class MedicalHistorySection(BaseModel):
    """Section 2: Medical History."""

    documented_conditions: list[CitedStatement] = Field(default_factory=list)
    important_health_events: list[CitedStatement] = Field(default_factory=list)
    hospital_or_consultation_records: list[CitedStatement] = Field(default_factory=list)
    historical_findings: list[CitedStatement] = Field(default_factory=list)


class CurrentHealthStatusSection(BaseModel):
    """Section 3: Current Health Status."""

    recent_medical_information: list[CitedStatement] = Field(default_factory=list)
    recent_reported_symptoms: list[CitedStatement] = Field(default_factory=list)
    changes_from_previous_records: list[CitedStatement] = Field(default_factory=list)
    unresolved_health_concerns: list[CitedStatement] = Field(default_factory=list)


class MedicationHistorySection(BaseModel):
    """Section 4: Medication History."""

    confirmed_medications: list[CitedStatement] = Field(default_factory=list)
    prescription_details: list[CitedStatement] = Field(default_factory=list)
    medication_changes: list[CitedStatement] = Field(default_factory=list)
    historical_medication_notes: list[CitedStatement] = Field(default_factory=list)
    active_status_note: str = (
        "Prescriptions from past dates are historical records unless explicitly confirmed as currently active."
    )


class AllergyInformationSection(BaseModel):
    """Section 5: Allergy Information."""

    documented_allergies: list[CitedStatement] = Field(default_factory=list)
    reactions: list[CitedStatement] = Field(default_factory=list)
    allergy_status_note: str


class LabDiagnosticItem(BaseModel):
    """Preserved lab result preserving original value, unit, date, and reference range."""

    test_name: str
    value: str
    unit: str | None = None
    reference_range: str | None = None
    test_date: str | None = None
    comparable_previous_result: str | None = None
    change_summary: str | None = None
    comparability_note: str | None = None
    evidence_origin: EvidenceOrigin = "extracted_document"
    source_ref_id: str | None = None


class LaboratoryAnalysisSection(BaseModel):
    """Section 6: Laboratory and Diagnostic Report Analysis."""

    results: list[LabDiagnosticItem] = Field(default_factory=list)
    summary_note: str = ""


class LongitudinalAnalysisSection(BaseModel):
    """Section 7: Longitudinal Health Analysis."""

    chronological_events: list[CitedStatement] = Field(default_factory=list)
    recurring_symptoms: list[CitedStatement] = Field(default_factory=list)
    changed_findings: list[CitedStatement] = Field(default_factory=list)
    comparable_lab_trends: list[CitedStatement] = Field(default_factory=list)
    medication_timeline_notes: list[CitedStatement] = Field(default_factory=list)
    chronological_patterns: list[CitedStatement] = Field(default_factory=list)
    clinical_clarifications_needed: list[str] = Field(default_factory=list)


class ImportantFindingItem(BaseModel):
    """Section 8 item: Important finding for doctor review."""

    finding: str
    relevance: str
    date: str | None = None
    evidence_origin: EvidenceOrigin
    source_ref_ids: list[str] = Field(default_factory=list)


class DoctorQuestionItem(BaseModel):
    """Section 9 item: Question grounded in patient history or missing info."""

    question: str
    rationale: str
    source_ref_ids: list[str] = Field(default_factory=list)


class DoctorBriefContent(BaseModel):
    """Full 10-section AI Doctor Brief payload."""

    ai_disclaimer: str = DOCTOR_BRIEF_DISCLAIMER
    insufficient_data: bool = False
    insufficient_data_message: str | None = None
    patient_overview: PatientOverviewSection
    medical_history: MedicalHistorySection
    current_health_status: CurrentHealthStatusSection
    medication_history: MedicationHistorySection
    allergy_information: AllergyInformationSection
    laboratory_and_diagnostic_analysis: LaboratoryAnalysisSection
    longitudinal_health_analysis: LongitudinalAnalysisSection
    important_findings_for_doctor_review: list[ImportantFindingItem] = Field(default_factory=list)
    questions_to_discuss_with_doctor: list[DoctorQuestionItem] = Field(default_factory=list)
    missing_or_unverified_information: list[str] = Field(default_factory=list)


class DoctorBriefResponse(BaseModel):
    """Persisted AI Doctor Brief record returned to the frontend."""

    id: str
    profile_id: str | None = None
    generated_content: DoctorBriefContent
    source_record_references: list[SourceRecordReference]
    workflow_stages: list[WorkflowStageRecord]
    records_analysed: int
    covered_period_start: date | None = None
    covered_period_end: date | None = None
    patient_consultation_notes: str | None = None
    status: Literal["draft", "approved", "insufficient_data"]
    version: int
    generated_at: datetime
    approved_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class DoctorBriefDashboardStats(BaseModel):
    """Live overview metadata for the AI Doctor Brief dashboard."""

    available_records_count: int
    latest_brief: DoctorBriefResponse | None = None
    briefs: list[dict[str, Any]] = Field(default_factory=list)
