export type EvidenceOrigin =
  | 'patient_reported'
  | 'clinician_documented'
  | 'extracted_document'
  | 'ai_observation';

export interface SourceRecordReference {
  ref_id: string;
  record_kind: string;
  document_type: string | null;
  event_date: string | null;
  uploaded_at: string | null;
  verification_status: string;
  evidence_origin: EvidenceOrigin;
  title_or_label: string;
}

export interface WorkflowStageRecord {
  stage: string;
  status: 'completed' | 'skipped' | 'failed';
  detail: string;
}

export interface CitedStatement {
  statement: string;
  date: string | null;
  evidence_origin: EvidenceOrigin;
  source_ref_ids: string[];
}

export interface LabDiagnosticItem {
  test_name: string;
  value: string;
  unit: string | null;
  reference_range: string | null;
  test_date: string | null;
  comparable_previous_result: string | null;
  change_summary: string | null;
  comparability_note: string | null;
  evidence_origin: EvidenceOrigin;
  source_ref_id: string | null;
}

export interface DoctorBriefContent {
  ai_disclaimer: string;
  insufficient_data: boolean;
  insufficient_data_message: string | null;
  patient_overview: {
    patient_context: string;
    generated_on: string;
    period_covered: string;
    records_count_by_type: Record<string, number>;
    missing_information: string[];
  };
  medical_history: {
    documented_conditions: CitedStatement[];
    important_health_events: CitedStatement[];
    hospital_or_consultation_records: CitedStatement[];
    historical_findings: CitedStatement[];
  };
  current_health_status: {
    recent_medical_information: CitedStatement[];
    recent_reported_symptoms: CitedStatement[];
    changes_from_previous_records: CitedStatement[];
    unresolved_health_concerns: CitedStatement[];
  };
  medication_history: {
    confirmed_medications: CitedStatement[];
    prescription_details: CitedStatement[];
    medication_changes: CitedStatement[];
    historical_medication_notes: CitedStatement[];
    active_status_note: string;
  };
  allergy_information: {
    documented_allergies: CitedStatement[];
    reactions: CitedStatement[];
    allergy_status_note: string;
  };
  laboratory_and_diagnostic_analysis: {
    results: LabDiagnosticItem[];
    summary_note: string;
  };
  longitudinal_health_analysis: {
    chronological_events: CitedStatement[];
    recurring_symptoms: CitedStatement[];
    changed_findings: CitedStatement[];
    comparable_lab_trends: CitedStatement[];
    medication_timeline_notes: CitedStatement[];
    chronological_patterns: CitedStatement[];
    clinical_clarifications_needed: string[];
  };
  important_findings_for_doctor_review: Array<{
    finding: string;
    relevance: string;
    date: string | null;
    evidence_origin: EvidenceOrigin;
    source_ref_ids: string[];
  }>;
  questions_to_discuss_with_doctor: Array<{
    question: string;
    rationale: string;
    source_ref_ids: string[];
  }>;
  missing_or_unverified_information: string[];
}

export interface DoctorBrief {
  id: string;
  profile_id: string | null;
  generated_content: DoctorBriefContent;
  source_record_references: SourceRecordReference[];
  workflow_stages: WorkflowStageRecord[];
  records_analysed: number;
  covered_period_start: string | null;
  covered_period_end: string | null;
  patient_consultation_notes: string | null;
  status: 'draft' | 'approved' | 'insufficient_data';
  version: number;
  generated_at: string;
  approved_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface DoctorBriefSummaryItem {
  id: string;
  version: number;
  status: 'draft' | 'approved' | 'insufficient_data';
  records_analysed: number;
  covered_period_start: string | null;
  covered_period_end: string | null;
  generated_at: string;
  approved_at: string | null;
}

export interface DoctorBriefDashboard {
  available_records_count: number;
  latest_brief: DoctorBrief | null;
  briefs: DoctorBriefSummaryItem[];
}
