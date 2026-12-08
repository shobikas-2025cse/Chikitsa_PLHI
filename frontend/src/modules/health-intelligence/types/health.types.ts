import type { VerificationStatus } from '../../../components';

export type RecordType =
  | 'lab_report'
  | 'vital_check'
  | 'clinical_note'
  | 'imaging_summary'
  | 'medication_review';

export interface HealthMeasurement {
  id: string;
  metricKey: string;
  label: string;
  value: number;
  unit: string;
  referenceRange?: string;
}

export interface HealthRecord {
  id: string;
  recordDate: string; // ISO YYYY-MM-DD
  recordType: RecordType;
  title: string;
  sourceDocumentName: string;
  providerOrLab?: string;
  verificationStatus: VerificationStatus;
  verifiedAt?: string;
  summary: string;
  measurements: HealthMeasurement[];
  notes?: string;
  isDemoData: boolean;
}

export interface HealthActivityItem {
  id: string;
  timestamp: string;
  action: string;
  recordId: string;
  sourceDocumentName: string;
  verificationStatus: VerificationStatus;
  isDemoData: boolean;
}

export interface HealthDashboardOverview {
  totalConfirmedRecords: number;
  pendingVerificationCount: number;
  latestConfirmedDate: string | null;
  trackedMetricsCount: number;
  confirmedRecords: HealthRecord[];
  recentActivity: HealthActivityItem[];
  isDemoData: boolean;
}

export type ChangeDirection =
  | 'increased'
  | 'decreased'
  | 'unchanged'
  | 'missing_data'
  | 'not_comparable';

export interface ReportComparisonRow {
  metricKey: string;
  label: string;
  previousValue: number | null;
  previousUnit: string | null;
  latestValue: number | null;
  latestUnit: string | null;
  unit: string | null;
  comparable: boolean;
  incompatibilityReason?: string;
  changeDirection: ChangeDirection;
  delta: number | null;
}

export interface ReportComparisonResult {
  previousReport: HealthRecord | null;
  latestReport: HealthRecord | null;
  rows: ReportComparisonRow[];
  isDemoData: boolean;
}

export interface TrendMetricOption {
  metricKey: string;
  label: string;
  unit: string;
}

export interface TrendDataPoint {
  date: string;
  formattedDate: string;
  value: number;
  unit: string;
  sourceDocumentName: string;
  recordId: string;
}

export interface TimelineFiltersState {
  search: string;
  recordType: RecordType | 'all';
  startDate: string;
  endDate: string;
  onlyVerified: boolean;
}

export interface CopilotSourceReference {
  recordId: string;
  sourceDocumentName: string;
  recordDate: string;
  recordType: RecordType;
  excerpt: string;
}

export interface CopilotMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  createdAt: string;
  grounded: boolean;
  unsupportedNotice?: string;
  sources: CopilotSourceReference[];
  isDemoResponse?: boolean;
}
