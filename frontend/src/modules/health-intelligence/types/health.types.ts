export interface ReferenceRange {
  min: number | string | null;
  max: number | string | null;
}

export interface PaginationMetadata {
  limit: number;
  offset: number;
  total: number;
  has_more: boolean;
}

export interface DashboardSourceDocument {
  id: string;
  file_name: string | null;
  document_type: string | null;
}

export interface DashboardRecentRecord {
  id: string;
  test_name: string | null;
  value: number | string | null;
  unit: string | null;
  reference_range: ReferenceRange;
  status: string | null;
  verified: boolean;
  created_at: string | null;
  report_date: string | null;
  source_document: DashboardSourceDocument;
}

export interface DashboardSummaryResponse {
  total_verified_records: number;
  total_medical_documents: number;
  latest_report_date: string | null;
  recent_verified_records: DashboardRecentRecord[];
  counts_by_status: Record<string, number>;
}

export interface VerifiedHealthRecord {
  id: string;
  document_id?: string;
  test_name: string | null;
  value: number | string | null;
  unit: string | null;
  reference_range: ReferenceRange;
  status: string | null;
  verified: true;
  created_at: string | null;
  report_date: string | null;
  source_document: {
    id: string;
    document_type: string | null;
    file_name: string | null;
    storage_path: string | null;
    extraction_status: string | null;
  };
}

export interface RecordsPageResponse {
  records: VerifiedHealthRecord[];
  count: number;
  pagination: PaginationMetadata;
}

export interface TimelineReport {
  id: string;
  documentName: string;
  documentType: string | null;
  reportDate: string | null;
  results: VerifiedHealthRecord[];
}

export type ComparisonKind =
  | 'matched'
  | 'unit_mismatch'
  | 'previous_only'
  | 'latest_only'
  | 'ambiguous';

export interface ComparisonDocumentSummary {
  id: string;
  file_name: string | null;
  document_type: string | null;
  report_date: string | null;
}

export interface ComparisonValueSide {
  value: number | string | null;
  unit: string | null;
  reference_min: number | string | null;
  reference_max: number | string | null;
  status: string | null;
}

export interface ComparisonRow {
  test_name: string;
  kind: ComparisonKind;
  previous: ComparisonValueSide[];
  latest: ComparisonValueSide[];
  previous_report_date: string;
  latest_report_date: string;
  previous_document_id: string;
  latest_document_id: string;
  present_in_both: boolean;
  difference: number | null;
  percentage_change: number | null;
  warnings: string[];
  explanation: string | null;
}

export interface ReportComparisonResponse {
  previous_document: ComparisonDocumentSummary;
  latest_document: ComparisonDocumentSummary;
  comparisons: ComparisonRow[];
  count: number;
}

export interface TrendReading {
  test_name: string | null;
  value: number;
  unit: string | null;
  reference_min: number | string | null;
  reference_max: number | string | null;
  status: string | null;
  report_date: string | null;
  source_document_name: string | null;
  document_type: string | null;
}

export interface TrendUnitSeries {
  unit: string | null;
  readings: TrendReading[];
}

export interface HealthTrendsResponse {
  test_name: string;
  readings: TrendReading[];
  unit_series: TrendUnitSeries[];
  count: number;
  insufficient_history: boolean;
  message: string | null;
  pagination: PaginationMetadata;
}

export interface AssistantSourceReference {
  record_id: string;
  report_name: string | null;
  report_date: string | null;
  test_name: string | null;
}

export interface AssistantChatResponse {
  answer: string;
  sources: AssistantSourceReference[];
  sufficient_information: boolean;
  session_id: string;
}

export interface ChatSessionMetadata {
  id: string;
  user_id: string;
  created_at: string;
  updated_at: string;
}

export interface AssistantChatMessage {
  id: string;
  session_id: string;
  role: string;
  content: string;
  sources: AssistantSourceReference[];
  created_at: string;
}

export interface SessionListResponse {
  sessions: ChatSessionMetadata[];
  count: number;
  pagination: PaginationMetadata;
}

export interface SessionHistoryResponse {
  session: ChatSessionMetadata;
  messages: AssistantChatMessage[];
  count: number;
  pagination: PaginationMetadata;
}

export interface SessionCreateResponse {
  session: ChatSessionMetadata;
}
