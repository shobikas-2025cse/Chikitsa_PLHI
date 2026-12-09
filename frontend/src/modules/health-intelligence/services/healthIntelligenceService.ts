import { apiClient, isMockModeEnabled } from '../../../services/apiClient';
import { buildReportComparison } from '../components/recordDisplayUtils';
import type {
  CopilotMessage,
  HealthDashboardOverview,
  HealthRecord,
  ReportComparisonResult,
  TimelineFiltersState,
} from '../types/health.types';
import {
  buildMockCopilotReply,
  DEMO_HEALTH_RECORDS,
  DEMO_RECENT_ACTIVITY,
  INITIAL_DEMO_COPILOT_MESSAGES,
} from './healthMockData';

/**
 * In-memory session chat store for mock mode.
 * Sensitive health data is NEVER persisted to browser localStorage.
 */
let inMemoryMockChatHistory: CopilotMessage[] = [
  ...INITIAL_DEMO_COPILOT_MESSAGES,
];

function delay(ms = 220): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function requireLiveBackendNotice(): never {
  throw new Error(
    'Backend API contracts in docs/API_CONTRACT.md are not yet finalized. Set VITE_USE_MOCK_DATA=true for demo mode or wire the finalized FastAPI endpoints.'
  );
}

/**
 * Fetches confirmed health records and dashboard summary metrics.
 * Only records with `verificationStatus === 'verified'` are included in confirmed summaries.
 */
export async function fetchConfirmedHealthRecords(): Promise<HealthDashboardOverview> {
  if (!isMockModeEnabled()) {
    // TODO(backend-contract): Replace with finalized FastAPI endpoint from docs/API_CONTRACT.md
    // Example when contract is ready: const { data } = await apiClient.get<HealthDashboardOverview>('<contract-path>');
    void apiClient;
    requireLiveBackendNotice();
  }

  await delay();

  const confirmedRecords = DEMO_HEALTH_RECORDS.filter(
    (record) => record.verificationStatus === 'verified'
  ).sort((a, b) => b.recordDate.localeCompare(a.recordDate));

  const pendingVerificationCount = DEMO_HEALTH_RECORDS.filter(
    (record) => record.verificationStatus !== 'verified'
  ).length;

  const uniqueMetrics = new Set<string>();
  for (const record of confirmedRecords) {
    for (const measurement of record.measurements) {
      uniqueMetrics.add(measurement.metricKey);
    }
  }

  return {
    totalConfirmedRecords: confirmedRecords.length,
    pendingVerificationCount,
    latestConfirmedDate: confirmedRecords[0]?.recordDate ?? null,
    trackedMetricsCount: uniqueMetrics.size,
    confirmedRecords,
    recentActivity: [...DEMO_RECENT_ACTIVITY],
    isDemoData: true,
  };
}

/**
 * Fetches timeline records in chronological order (newest first by default),
 * applying search, date range, record type, and verification status filters.
 */
export async function fetchTimelineRecords(
  filters?: Partial<TimelineFiltersState>
): Promise<HealthRecord[]> {
  if (!isMockModeEnabled()) {
    // TODO(backend-contract): Replace with finalized FastAPI timeline endpoint
    void apiClient;
    requireLiveBackendNotice();
  }

  await delay();

  const searchTerm = (filters?.search ?? '').trim().toLowerCase();
  const recordType = filters?.recordType ?? 'all';
  const startDate = filters?.startDate ?? '';
  const endDate = filters?.endDate ?? '';
  const onlyVerified = filters?.onlyVerified ?? false;

  return DEMO_HEALTH_RECORDS.filter((record) => {
    if (onlyVerified && record.verificationStatus !== 'verified') {
      return false;
    }
    if (recordType !== 'all' && record.recordType !== recordType) {
      return false;
    }
    if (startDate && record.recordDate < startDate) {
      return false;
    }
    if (endDate && record.recordDate > endDate) {
      return false;
    }
    if (searchTerm) {
      const searchableText = [
        record.title,
        record.sourceDocumentName,
        record.summary,
        record.providerOrLab ?? '',
        ...record.measurements.map((m) => m.label),
      ]
        .join(' ')
        .toLowerCase();

      if (!searchableText.includes(searchTerm)) {
        return false;
      }
    }
    return true;
  }).sort((a, b) => b.recordDate.localeCompare(a.recordDate));
}

/**
 * Fetches side-by-side comparison between two confirmed reports.
 * Defaults to comparing the two most recent confirmed lab reports.
 */
export async function fetchReportComparison(
  previousRecordId?: string,
  latestRecordId?: string
): Promise<ReportComparisonResult> {
  if (!isMockModeEnabled()) {
    // TODO(backend-contract): Replace with finalized FastAPI comparison endpoint
    void apiClient;
    requireLiveBackendNotice();
  }

  await delay(180);

  const confirmedComparableReports = DEMO_HEALTH_RECORDS.filter(
    (r) =>
      r.verificationStatus === 'verified' && r.measurements.length > 0
  ).sort((a, b) => b.recordDate.localeCompare(a.recordDate));

  const confirmedLabReports = confirmedComparableReports.filter(
    (r) => r.recordType === 'lab_report'
  );

  const defaultLatest =
    confirmedLabReports[0] ?? confirmedComparableReports[0] ?? null;
  const defaultPrevious =
    confirmedLabReports[1] ?? confirmedComparableReports[1] ?? null;

  const latestReport = latestRecordId
    ? confirmedComparableReports.find((r) => r.id === latestRecordId) ??
      defaultLatest
    : defaultLatest;

  const previousReport = previousRecordId
    ? confirmedComparableReports.find((r) => r.id === previousRecordId) ??
      defaultPrevious
    : defaultPrevious;

  return buildReportComparison(previousReport, latestReport, true);
}

/**
 * Fetches Copilot conversation history for the current session.
 */
export async function fetchCopilotHistory(): Promise<CopilotMessage[]> {
  if (!isMockModeEnabled()) {
    // TODO(backend-contract): Replace with finalized FastAPI copilot history endpoint
    void apiClient;
    requireLiveBackendNotice();
  }

  await delay(150);
  return [...inMemoryMockChatHistory];
}

/**
 * Persists a single Copilot message into the session store (or backend when wired).
 */
export async function saveCopilotMessage(
  message: CopilotMessage
): Promise<CopilotMessage> {
  if (!isMockModeEnabled()) {
    // TODO(backend-contract): Replace with finalized FastAPI copilot save-message endpoint
    void apiClient;
    requireLiveBackendNotice();
  }

  inMemoryMockChatHistory = [...inMemoryMockChatHistory, message];
  return message;
}

/**
 * Sends a user question to the Personal Health Copilot service.
 * Uses strictly grounded mock logic until FastAPI + Gemini backend contracts exist.
 */
export async function sendCopilotQuestion(
  question: string
): Promise<{ userMessage: CopilotMessage; assistantMessage: CopilotMessage }> {
  const trimmed = question.trim();
  if (!trimmed) {
    throw new Error('Please enter a question before sending.');
  }

  if (!isMockModeEnabled()) {
    // TODO(backend-contract): Replace with finalized FastAPI + Gemini Copilot endpoint
    void apiClient;
    requireLiveBackendNotice();
  }

  const userMessage: CopilotMessage = {
    id: `user-msg-${Date.now()}`,
    role: 'user',
    content: trimmed,
    createdAt: new Date().toISOString(),
    grounded: true,
    sources: [],
  };

  await saveCopilotMessage(userMessage);
  await delay(350);

  const assistantMessage = buildMockCopilotReply(trimmed);
  await saveCopilotMessage(assistantMessage);

  return { userMessage, assistantMessage };
}

export function resetMockCopilotSession(): void {
  inMemoryMockChatHistory = [...INITIAL_DEMO_COPILOT_MESSAGES];
}
export interface VerifiedHealthRecord {
  id: string;
  document_id: string;
  test_name: string | null;
  value: number | string | null;
  unit: string | null;
  reference_range: { min: number | string | null; max: number | string | null };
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

interface RecordsPageResponse {
  records: VerifiedHealthRecord[];
  count: number;
  pagination: {
    limit: number;
    offset: number;
    total: number;
    has_more: boolean;
  };
}

export interface TimelineReport {
  id: string;
  documentName: string;
  documentType: string | null;
  reportDate: string | null;
  results: VerifiedHealthRecord[];
}

const API_PAGE_SIZE = 100;

/** Fetch every endpoint page so client-side report grouping, counts and filters are complete. */
export async function fetchVerifiedTimelineReports(): Promise<TimelineReport[]> {
  const allRecords: VerifiedHealthRecord[] = [];
  let offset = 0;
  let total = 0;

  do {
    const { data } = await apiClient.get<RecordsPageResponse>('/records', {
      params: { limit: API_PAGE_SIZE, offset },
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
    const report = grouped.get(document.id) ?? {
      id: document.id,
      documentName: document.file_name?.trim() || 'Unnamed source document',
      documentType: document.document_type,
      reportDate: record.report_date,
      results: [],
    };
    // Keep the date supplied by medical_documents.report_date, never created_at.
    if (!report.reportDate && record.report_date) report.reportDate = record.report_date;
    report.results.push(record);
    grouped.set(document.id, report);
  }

  return [...grouped.values()].sort((a, b) => {
    const left = a.reportDate ?? '';
    const right = b.reportDate ?? '';
    return right.localeCompare(left) || a.documentName.localeCompare(b.documentName);
  });
}
