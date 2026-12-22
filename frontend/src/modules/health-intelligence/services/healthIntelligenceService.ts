import { isAuthenticationRequired } from '../../../auth/accessTokenProvider';
import { apiClient } from '../../../services/apiClient';
import type {
  AssistantChatResponse,
  DashboardSummaryResponse,
  EligibleComparisonReportsResponse,
  HealthTrendsResponse,
  MultiReportComparisonResponse,
  RecordsPageResponse,
  ReportComparisonResponse,
  SessionCreateResponse,
  SessionHistoryResponse,
  SessionListResponse,
  TimelineReport,
  VerifiedHealthRecord,
} from '../types/health.types';

export type {
  AssistantChatMessage,
  AssistantChatResponse,
  AssistantSourceReference,
  ChatSessionMetadata,
  ComparisonDocumentSummary,
  ComparisonKind,
  ComparisonRow,
  ComparisonValueSide,
  DashboardRecentRecord,
  DashboardSummaryResponse,
  EligibleComparisonReport,
  EligibleComparisonReportsResponse,
  FamilyProfile,
  FamilyProfileListResponse,
  HealthTrendsResponse,
  LongitudinalTrendType,
  MultiComparisonCell,
  MultiComparisonParameterRow,
  MultiComparisonReportSummary,
  MultiReportComparisonResponse,
  PaginationMetadata,
  ReferenceSourceType,
  ReferenceStatusType,
  ReportComparisonResponse,
  SessionCreateResponse,
  SessionHistoryResponse,
  SessionListResponse,
  TimelineReport,
  TrendReading,
  TrendUnitSeries,
  VerifiedHealthRecord,
} from '../types/health.types';

const API_PAGE_SIZE = 100;

export function isUnauthenticatedError(error: unknown): boolean {
  if (isAuthenticationRequired(error)) return true;
  return (
    typeof error === 'object' &&
    error !== null &&
    'status' in error &&
    error.status === 401
  );
}

export function extractApiErrorMessage(
  error: unknown,
  fallback = 'An unexpected error occurred while contacting the health service.'
): string {
  const rawMessage =
    error instanceof Error && error.message
      ? error.message
      : typeof error === 'object' &&
          error !== null &&
          'message' in error &&
          typeof error.message === 'string' &&
          error.message.trim()
        ? error.message
        : '';
  const code =
    typeof error === 'object' && error !== null && 'code' in error
      ? error.code
      : undefined;
  if (
    code === 'ECONNABORTED' ||
    /timeout of \d+ms exceeded/i.test(rawMessage)
  ) {
    return 'The request timed out while waiting for the health backend. Check that the backend server is running and try again.';
  }
  return rawMessage || fallback;
}

/** GET /api/v1/dashboard/summary */
export async function fetchDashboardSummary(
  recentLimit = 10,
  profileId?: string
): Promise<DashboardSummaryResponse> {
  const { data } = await apiClient.get<DashboardSummaryResponse>(
    '/dashboard/summary',
    {
      params: {
        recent_limit: recentLimit,
        ...(profileId ? { profile_id: profileId } : {}),
      },
    }
  );
  return data;
}

/**
 * Fetch every page from GET /api/v1/records so client-side report grouping,
 * counts, and timeline filters stay complete.
 */
export async function fetchVerifiedTimelineReports(
  profileId?: string
): Promise<TimelineReport[]> {
  const allRecords: VerifiedHealthRecord[] = [];
  let offset = 0;
  let total = 0;

  do {
    const { data } = await apiClient.get<RecordsPageResponse>('/records', {
      params: {
        limit: API_PAGE_SIZE,
        offset,
        ...(profileId ? { profile_id: profileId } : {}),
      },
    });
    const page = data.records.filter((record) => record.verified === true);
    allRecords.push(...page);
    total = data.pagination.total;
    if (!data.pagination.has_more) break;
    if (page.length === 0) {
      throw new Error('The records API returned an incomplete timeline page.');
    }
    offset += data.pagination.limit;
  } while (offset < total);

  const grouped = new Map<string, TimelineReport>();
  for (const record of allRecords) {
    const document = record.source_document;
    const originalFileName = document.file_name?.trim() || 'Unnamed source document';
    const displayName = document.display_name?.trim() || originalFileName;
    const report = grouped.get(document.id) ?? {
      id: document.id,
      documentName: displayName,
      originalFileName,
      documentType: document.document_type,
      reportDate: record.report_date,
      results: [],
    };
    // Keep the date supplied by medical_documents.report_date, never created_at.
    if (!report.reportDate && record.report_date) {
      report.reportDate = record.report_date;
    }
    report.results.push(record);
    grouped.set(document.id, report);
  }

  return [...grouped.values()].sort((a, b) => {
    const left = a.reportDate ?? '';
    const right = b.reportDate ?? '';
    return right.localeCompare(left) || a.documentName.localeCompare(b.documentName);
  });
}

/** GET /api/v1/comparison */
export async function fetchReportComparison(
  previousDocumentId: string,
  latestDocumentId: string
): Promise<ReportComparisonResponse> {
  const { data } = await apiClient.get<ReportComparisonResponse>('/comparison', {
    params: {
      previous_document_id: previousDocumentId,
      latest_document_id: latestDocumentId,
    },
  });
  return data;
}

export interface FetchEligibleComparisonReportsParams {
  from_month?: string;
  to_month?: string;
  profile_id?: string;
  document_type?: string;
}

/** GET /api/v1/comparison/reports */
export async function fetchEligibleComparisonReports(
  params: FetchEligibleComparisonReportsParams = {}
): Promise<EligibleComparisonReportsResponse> {
  const queryParams: Record<string, string> = {};
  if (params.from_month?.trim()) queryParams.from_month = params.from_month.trim();
  if (params.to_month?.trim()) queryParams.to_month = params.to_month.trim();
  if (params.profile_id?.trim()) queryParams.profile_id = params.profile_id.trim();
  if (params.document_type?.trim() && params.document_type.trim() !== 'all') {
    queryParams.document_type = params.document_type.trim();
  }
  const { data } = await apiClient.get<EligibleComparisonReportsResponse>(
    '/comparison/reports',
    { params: queryParams }
  );
  return data;
}

/** POST /api/v1/comparison/multi */
export async function fetchMultiReportComparison(params: {
  documentIds: string[];
  profileId?: string;
  tolerancePercent?: number;
}): Promise<MultiReportComparisonResponse> {
  const { data } = await apiClient.post<MultiReportComparisonResponse>(
    '/comparison/multi',
    {
      document_ids: params.documentIds,
      ...(params.profileId ? { profile_id: params.profileId } : {}),
      tolerance_percent: params.tolerancePercent ?? 0,
    }
  );
  return data;
}

export interface FetchHealthTrendsParams {
  test_name: string;
  start_date?: string;
  end_date?: string;
  limit?: number;
  offset?: number;
  profile_id?: string;
}

/** GET /api/v1/trends */
export async function fetchHealthTrends(
  params: FetchHealthTrendsParams
): Promise<HealthTrendsResponse> {
  const queryParams: Record<string, string | number> = {
    test_name: params.test_name.trim(),
    limit: params.limit ?? 50,
    offset: params.offset ?? 0,
  };
  if (params.start_date) queryParams.start_date = params.start_date;
  if (params.end_date) queryParams.end_date = params.end_date;
  if (params.profile_id) queryParams.profile_id = params.profile_id;

  const { data } = await apiClient.get<HealthTrendsResponse>('/trends', {
    params: queryParams,
  });
  return data;
}

/** POST /api/v1/assistant/chat */
export async function sendCopilotChat(
  question: string,
  sessionId: string | null = null,
  profileId?: string
): Promise<AssistantChatResponse> {
  const { data } = await apiClient.post<AssistantChatResponse>(
    '/assistant/chat',
    {
      question: question.trim(),
      session_id: sessionId,
      ...(profileId ? { profile_id: profileId } : {}),
    }
  );
  return data;
}

/** GET /api/v1/assistant/sessions */
export async function listCopilotSessions(
  limit = 20,
  offset = 0
): Promise<SessionListResponse> {
  const { data } = await apiClient.get<SessionListResponse>(
    '/assistant/sessions',
    { params: { limit, offset } }
  );
  return data;
}

/** GET /api/v1/assistant/sessions/{session_id} */
export async function getCopilotSessionHistory(
  sessionId: string,
  limit = 50,
  offset = 0
): Promise<SessionHistoryResponse> {
  const { data } = await apiClient.get<SessionHistoryResponse>(
    `/assistant/sessions/${sessionId}`,
    { params: { limit, offset } }
  );
  return data;
}

/** POST /api/v1/assistant/sessions */
export async function createCopilotSession(): Promise<SessionCreateResponse> {
  const { data } = await apiClient.post<SessionCreateResponse>(
    '/assistant/sessions'
  );
  return data;
}

/** DELETE /api/v1/assistant/sessions/{session_id} */
export async function deleteCopilotSession(sessionId: string): Promise<void> {
  await apiClient.delete(`/assistant/sessions/${sessionId}`);
}
