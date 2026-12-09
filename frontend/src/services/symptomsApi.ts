import { requestJson } from './api';
import type {
  ConfirmedMedicationOption,
  PaginatedSymptoms,
  SymptomListQuery,
  SymptomLog,
  SymptomMutationResult,
  SymptomOrganiseResult,
  SymptomPayload,
  SymptomSummary,
  SymptomTrends,
  TrendBucketUnit,
} from '../types/symptoms';

function buildQuery(params: SymptomListQuery): string {
  const sp = new URLSearchParams();
  if (params.limit !== undefined) sp.set('limit', String(params.limit));
  if (params.offset !== undefined) sp.set('offset', String(params.offset));
  if (params.severity) sp.set('severity', params.severity);
  if (params.entry_type) sp.set('entry_type', params.entry_type);
  if (params.medication_id) sp.set('medication_id', params.medication_id);
  if (params.from) sp.set('from', params.from);
  if (params.to) sp.set('to', params.to);
  if (params.q && params.q.trim()) sp.set('q', params.q.trim());
  const qs = sp.toString();
  return qs ? `?${qs}` : '';
}

export const symptomsApi = {
  listConfirmedMedications() {
    return requestJson<ConfirmedMedicationOption[]>('/api/symptoms/medications');
  },
  listSymptoms(query: SymptomListQuery = {}) {
    return requestJson<PaginatedSymptoms>(`/api/symptoms${buildQuery(query)}`);
  },
  getSymptom(id: string) {
    return requestJson<SymptomLog>(`/api/symptoms/${id}`);
  },
  createSymptom(payload: SymptomPayload) {
    return requestJson<SymptomMutationResult>('/api/symptoms', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },
  updateSymptom(id: string, payload: SymptomPayload) {
    return requestJson<SymptomMutationResult>(`/api/symptoms/${id}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  },
  deleteSymptom(id: string) {
    return requestJson<{ deleted: boolean }>(`/api/symptoms/${id}`, {
      method: 'DELETE',
    });
  },
  getSummary() {
    return requestJson<SymptomSummary>('/api/symptoms/summary');
  },
  getTrends(params: { from?: string; to?: string; bucket?: TrendBucketUnit; timezone?: string } = {}) {
    const sp = new URLSearchParams();
    if (params.from) sp.set('from', params.from);
    if (params.to) sp.set('to', params.to);
    if (params.bucket) sp.set('bucket', params.bucket);
    if (params.timezone) sp.set('timezone', params.timezone);
    const qs = sp.toString();
    return requestJson<SymptomTrends>(`/api/symptoms/trends${qs ? `?${qs}` : ''}`);
  },
  organiseFreeText(freeText: string) {
    return requestJson<SymptomOrganiseResult>('/api/symptoms/organise', {
      method: 'POST',
      body: JSON.stringify({ free_text: freeText }),
    });
  },
};
