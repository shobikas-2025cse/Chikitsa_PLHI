import { apiClient } from '../../../services/apiClient';

export interface ConfirmedPrescriptionSummary {
  id: string;
  file_name: string | null;
  display_name?: string | null;
  report_date: string | null;
  items: Array<{ id: string; medicine_name: string; dosage: string | null; frequency: string | null; duration: string | null; instructions: string | null }>;
}

export interface PrescriptionFieldChange {
  field: 'dosage' | 'frequency' | 'duration' | 'instructions';
  previous: string;
  latest: string;
}

export interface PrescriptionComparisonRow {
  medicine_name: string;
  status: 'continued' | 'changed' | 'added' | 'discontinued' | 'ambiguous';
  previous: Array<{ id: string; dosage: string | null; frequency: string | null; duration: string | null; instructions: string | null }>;
  latest: Array<{ id: string; dosage: string | null; frequency: string | null; duration: string | null; instructions: string | null }>;
  field_changes: PrescriptionFieldChange[];
}

export interface PrescriptionComparisonResponse {
  previous_prescription: { id: string; file_name: string | null; display_name?: string | null; report_date: string | null };
  latest_prescription: { id: string; file_name: string | null; display_name?: string | null; report_date: string | null };
  comparisons: PrescriptionComparisonRow[];
  count: number;
}

export async function fetchConfirmedPrescriptions(
  profileId?: string
): Promise<ConfirmedPrescriptionSummary[]> {
  const { data } = await apiClient.get<{ prescriptions: ConfirmedPrescriptionSummary[] }>(
    '/comparison/prescriptions',
    {
      params: profileId ? { profile_id: profileId } : undefined,
    }
  );
  return data.prescriptions;
}

export async function fetchPrescriptionComparison(
  previousDocumentId: string,
  latestDocumentId: string
): Promise<PrescriptionComparisonResponse> {
  const { data } = await apiClient.get<PrescriptionComparisonResponse>(
    '/comparison/prescriptions/compare',
    { params: { previous_document_id: previousDocumentId, latest_document_id: latestDocumentId } }
  );
  return data;
}
