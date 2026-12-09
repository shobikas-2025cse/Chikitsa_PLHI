import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import { SymptomTrackingPage } from '../pages/SymptomTrackingPage';
import { symptomsApi } from '../services/symptomsApi';
import type { SymptomLog } from '../types/symptoms';

vi.mock('../services/symptomsApi', () => ({
  symptomsApi: {
    listConfirmedMedications: vi.fn(),
    listSymptoms: vi.fn(),
    getSummary: vi.fn(),
    getTrends: vi.fn(),
    createSymptom: vi.fn(),
    updateSymptom: vi.fn(),
    deleteSymptom: vi.fn(),
    organiseFreeText: vi.fn(),
  },
}));

const mockedApi = vi.mocked(symptomsApi);

const SAMPLE_ENTRY: SymptomLog = {
  id: '00000000-0000-4000-8000-000000000010',
  profile_id: null,
  symptom_name: 'Mild dizziness',
  description: 'Felt lightheaded after standing',
  severity: 'mild',
  occurred_at: '2026-12-01T12:00:00Z',
  time_known: false,
  entry_type: 'possible_side_effect',
  related_medication_id: null,
  related_medication_name: 'Amlodipine 5mg',
  medication_is_active: false,
  notes: null,
  created_at: '2026-12-01T12:00:00Z',
  updated_at: '2026-12-01T12:00:00Z',
};

describe('SymptomTrackingPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockedApi.listConfirmedMedications.mockResolvedValue([
      { id: 'med-1', name: 'Metformin 500mg', event_date: '2026-12-01', family_member_id: null },
    ]);
    mockedApi.getSummary.mockResolvedValue({
      total_entries: 1,
      entries_last_30_days: 1,
      severity_counts: { mild: 1, moderate: 0, severe: 0 },
      top_symptoms: [{ symptom_name: 'Mild dizziness', count: 1 }],
      recent_entries: [SAMPLE_ENTRY],
    });
    mockedApi.getTrends.mockResolvedValue({
      from_date: '2026-11-01',
      to_date: '2026-12-01',
      bucket: 'week',
      timezone: 'Asia/Kolkata',
      buckets: [
        { bucket_start: '2026-11-23', total_count: 0, mild_count: 0, moderate_count: 0, severe_count: 0 },
        { bucket_start: '2026-11-30', total_count: 1, mild_count: 1, moderate_count: 0, severe_count: 0 },
      ],
    });
    mockedApi.listSymptoms.mockResolvedValue({
      items: [SAMPLE_ENTRY],
      total: 1,
      limit: 20,
      offset: 0,
    });
  });

  it('renders disclaimers, non-color severity selector, side-effect label, and inactive medicine note', async () => {
    render(<SymptomTrackingPage />);

    expect(screen.getByRole('note', { name: /symptom tracking disclaimer/i })).toHaveTextContent(
      /Symptom entries are user-reported records for personal health tracking/i,
    );
    expect(
      screen.getByText(/These charts show only what you reported\. They are not medical conclusions\./i),
    ).toBeInTheDocument();
    expect(screen.getByText(/How would you rate it\?/i)).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Mild dizziness' })).toBeInTheDocument();
    });
    expect(screen.getAllByText('User-reported possible side effect').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/no longer in your confirmed medicines/i)).toBeInTheDocument();
  });

  it('requires confirmation before deleting and preserves input when save fails', async () => {
    const user = userEvent.setup();
    mockedApi.createSymptom.mockRejectedValue(new Error('Network unavailable'));
    mockedApi.deleteSymptom.mockResolvedValue({ deleted: true });

    render(<SymptomTrackingPage />);
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Mild dizziness' })).toBeInTheDocument());

    const nameInput = screen.getByPlaceholderText(/mild dizziness, dry cough/i);
    await user.type(nameInput, 'Dry cough');
    await user.click(screen.getByRole('button', { name: /save symptom entry/i }));

    await waitFor(() => expect(screen.getByText('Network unavailable')).toBeInTheDocument());
    expect(nameInput).toHaveValue('Dry cough');

    await user.click(screen.getByRole('button', { name: 'Delete' }));
    expect(screen.getByRole('dialog')).toHaveTextContent(/Confirm deletion/i);
    await user.click(screen.getByRole('button', { name: /yes, delete entry/i }));

    await waitFor(() => expect(mockedApi.deleteSymptom).toHaveBeenCalledWith(SAMPLE_ENTRY.id));
  });
});
