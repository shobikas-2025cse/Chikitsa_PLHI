export type SeverityLevel = 'mild' | 'moderate' | 'severe';
export type EntryType = 'symptom' | 'possible_side_effect';
export type TrendBucketUnit = 'day' | 'week' | 'month';

export interface SafetyNotice {
  level: 'none' | 'urgent' | 'self_harm';
  message: string | null;
  emergency_number: string | null;
}

export interface SymptomLog {
  id: string;
  profile_id: string | null;
  symptom_name: string;
  description: string | null;
  severity: SeverityLevel;
  occurred_at: string;
  time_known: boolean;
  entry_type: EntryType;
  related_medication_id: string | null;
  related_medication_name: string | null;
  medication_is_active: boolean | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface SymptomPayload {
  profile_id?: string | null;
  symptom_name: string;
  description: string | null;
  severity: SeverityLevel;
  occurred_at: string;
  time_known: boolean;
  entry_type: EntryType;
  related_medication_id: string | null;
  notes: string | null;
}

export interface SymptomMutationResult {
  entry: SymptomLog;
  safety_notice: SafetyNotice;
}

export interface ConfirmedMedicationOption {
  id: string;
  name: string;
  event_date: string;
  family_member_id: string | null;
}

export interface SymptomSummary {
  total_entries: number;
  entries_last_30_days: number;
  severity_counts: Record<SeverityLevel, number>;
  top_symptoms: Array<{ symptom_name: string; count: number }>;
  recent_entries: SymptomLog[];
}

export interface TrendBucket {
  bucket_start: string;
  total_count: number;
  mild_count: number;
  moderate_count: number;
  severe_count: number;
}

export interface SymptomTrends {
  from_date: string;
  to_date: string;
  bucket: TrendBucketUnit;
  timezone: string;
  buckets: TrendBucket[];
}

export interface SymptomListQuery {
  limit?: number;
  offset?: number;
  severity?: SeverityLevel | '';
  entry_type?: EntryType | '';
  medication_id?: string;
  from?: string;
  to?: string;
  q?: string;
}

export interface PaginatedSymptoms {
  items: SymptomLog[];
  total: number;
  limit: number;
  offset: number;
}

export interface SymptomOrganisedDraft {
  symptom_name: string;
  severity: SeverityLevel | null;
  time_context: string | null;
}

export interface SymptomOrganiseResult {
  status: 'ai_organised_unconfirmed';
  original_text: string;
  drafts: SymptomOrganisedDraft[];
}
