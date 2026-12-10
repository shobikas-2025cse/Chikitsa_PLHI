import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import { DoctorBriefPage } from '../pages/DoctorBriefPage';
import { doctorBriefsApi } from '../services/doctorBriefsApi';
import type { DoctorBrief } from '../types/doctorBriefs';

vi.mock('../services/doctorBriefsApi', () => ({
  doctorBriefsApi: {
    getDashboard: vi.fn(),
    generateBrief: vi.fn(),
    getBrief: vi.fn(),
    approveBrief: vi.fn(),
    downloadPdf: vi.fn(),
  },
}));

const mockedApi = vi.mocked(doctorBriefsApi);

const DRAFT_BRIEF: DoctorBrief = {
  id: '00000000-0000-4000-8000-000000000099',
  profile_id: null,
  generated_content: {
    ai_disclaimer:
      'This Doctor Brief is an AI-generated summary of available records in Chikitsa. It is NOT a certified diagnosis, prescription, or official clinician report, and does not replace professional medical evaluation.',
    insufficient_data: false,
    insufficient_data_message: null,
    patient_overview: {
      patient_context: 'Primary adult account holder',
      generated_on: '2026-12-09',
      period_covered: '2026-09-01 to 2026-12-05',
      records_count_by_type: { documents: 2, symptom_logs: 1 },
      missing_information: ['No allergies recorded'],
    },
    medical_history: {
      documented_conditions: [
        {
          statement: 'Elevated HbA1c noted in lab report.',
          date: '2026-12-01',
          evidence_origin: 'extracted_document',
          source_ref_ids: ['ext:1'],
        },
      ],
      important_health_events: [],
      hospital_or_consultation_records: [],
      historical_findings: [],
    },
    current_health_status: {
      recent_medical_information: [],
      recent_reported_symptoms: [],
      changes_from_previous_records: [],
      unresolved_health_concerns: [],
    },
    medication_history: {
      confirmed_medications: [],
      prescription_details: [],
      medication_changes: [],
      historical_medication_notes: [],
      active_status_note: 'Past prescriptions are historical unless confirmed.',
    },
    allergy_information: {
      documented_allergies: [],
      reactions: [],
      allergy_status_note: 'No allergy records found.',
    },
    laboratory_and_diagnostic_analysis: {
      results: [
        {
          test_name: 'HbA1c',
          value: '7.8',
          unit: '%',
          reference_range: '4.0-5.6 %',
          test_date: '2026-12-01',
          comparable_previous_result: '7.1 %',
          change_summary: '+0.7%',
          comparability_note: null,
          evidence_origin: 'extracted_document',
          source_ref_id: 'ext:1',
        },
      ],
      summary_note: '',
    },
    longitudinal_health_analysis: {
      chronological_events: [],
      recurring_symptoms: [],
      changed_findings: [],
      comparable_lab_trends: [],
      medication_timeline_notes: [],
      chronological_patterns: [],
      clinical_clarifications_needed: [],
    },
    important_findings_for_doctor_review: [],
    questions_to_discuss_with_doctor: [
      {
        question: 'Review HbA1c change?',
        rationale: 'Lab increased from 7.1% to 7.8%.',
        source_ref_ids: ['ext:1'],
      },
    ],
    missing_or_unverified_information: ['No allergy information available.'],
  },
  source_record_references: [
    {
      ref_id: 'ext:1',
      record_kind: 'extraction',
      document_type: 'lab_report',
      event_date: '2026-12-01',
      uploaded_at: '2026-12-01T10:00:00Z',
      verification_status: 'verified',
      evidence_origin: 'extracted_document',
      title_or_label: 'HbA1c Follow-up',
    },
  ],
  workflow_stages: [
    { stage: 'retrieve_records', status: 'completed', detail: 'Retrieved 3 records.' },
    { stage: 'validate_citations_and_safety', status: 'completed', detail: 'Verified citations.' },
  ],
  records_analysed: 3,
  covered_period_start: '2026-09-01',
  covered_period_end: '2026-12-05',
  patient_consultation_notes: null,
  status: 'draft',
  version: 1,
  generated_at: '2026-12-09T07:00:00Z',
  approved_at: null,
  created_at: '2026-12-09T07:00:00Z',
  updated_at: '2026-12-09T07:00:00Z',
};

describe('DoctorBriefPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockedApi.getDashboard.mockResolvedValue({
      available_records_count: 3,
      latest_brief: null,
      briefs: [],
    });
    mockedApi.generateBrief.mockResolvedValue(DRAFT_BRIEF);
    mockedApi.approveBrief.mockResolvedValue({
      ...DRAFT_BRIEF,
      status: 'approved',
      approved_at: '2026-12-09T07:05:00Z',
      patient_consultation_notes: 'Ask about HbA1c',
    });
  });

  it('generates brief from existing records, inspects citation, and requires approval before PDF download', async () => {
    const user = userEvent.setup();
    render(<DoctorBriefPage />);

    await waitFor(() => expect(screen.getByText('3')).toBeInTheDocument());
    await user.click(screen.getByRole('button', { name: /generate doctor brief/i }));

    await waitFor(() => expect(screen.getByText(/Elevated HbA1c noted in lab report\./i)).toBeInTheDocument());

    const downloadBtn = screen.getByRole('button', { name: /download approved pdf/i });
    expect(downloadBtn).toBeDisabled();

    await user.click(screen.getByRole('button', { name: 'ext:1' }));
    expect(screen.getByText(/Source Record: ext:1/i)).toBeInTheDocument();

    await user.type(screen.getByLabelText(/personal consultation notes/i), 'Ask about HbA1c');
    await user.click(screen.getByRole('button', { name: /approve doctor brief/i }));

    await waitFor(() => expect(downloadBtn).toBeEnabled());
  });
});
