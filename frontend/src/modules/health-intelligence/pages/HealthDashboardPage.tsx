import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { ShareButton } from '../../../sharing/ShareButton';
import {
  Activity,
  BotMessageSquare,
  CalendarClock,
  CalendarDays,
  CheckCircle2,
  Eye,
  FileCheck2,
  FileText,
  FileUp,
  FolderOpen,
  GitCompareArrows,
  LineChart,
  Users,
} from 'lucide-react';
import {
  AuthRequiredState,
  Card,
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
  StatusBadge,
} from '../../../components';
import { useDocumentTitle } from '../../../hooks/useDocumentTitle';
import {
  formatProfileDemographics,
  formatRelationshipLabel,
  useActiveProfile,
} from '../context/ActiveProfileContext';
import { DocumentPreviewModal } from '../components/DocumentPreviewModal';
import { MetricCard } from '../components/MetricCard';
import {
  formatDateTime,
  formatReferenceRange,
  formatReportDate,
} from '../components/recordDisplayUtils';
import { useHealthDashboard } from '../hooks/useHealthDashboard';
import { listMedicalDocuments } from '../services/documentService';
import { HEALTH_INTELLIGENCE_QUERY_KEY } from '../services/documentWorkflow';
import {
  extractApiErrorMessage,
  isUnauthenticatedError,
} from '../services/healthIntelligenceService';
import type { DocumentLifecycleSummary } from '../types/health.types';

export function HealthDashboardPage() {
  useDocumentTitle('Health Dashboard');
  const {
    profiles,
    activeProfileId,
    activeProfile,
    setActiveProfileId,
  } = useActiveProfile();
  const [previewDoc, setPreviewDoc] = useState<DocumentLifecycleSummary | null>(null);

  const summaryQuery = useHealthDashboard(10, activeProfileId || undefined);
  const documentsQuery = useQuery({
    queryKey: [...HEALTH_INTELLIGENCE_QUERY_KEY, 'documents', activeProfileId || 'all'],
    queryFn: () => listMedicalDocuments(activeProfileId || undefined),
  });
  const summary = summaryQuery.data;
  const documents = documentsQuery.data?.documents ?? [];
  const docStatusCounts = documentsQuery.data?.status_counts ?? {};
  const statusEntries = summary
    ? Object.entries(summary.counts_by_status)
    : [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Health Dashboard"
        subtitle="Overview of your verified health records, uploaded medical documents, and confirmation status."
        actions={
          <>
            <Link
              to="/health/documents/new"
              className="inline-flex items-center gap-2 rounded-lg bg-[#3F806F] px-3.5 py-2 text-sm font-medium text-white hover:bg-[#356c5e]"
            >
              <FileUp className="h-4 w-4" aria-hidden="true" />
              Upload Document
            </Link>
            <Link
              to="/health/documents"
              className="inline-flex items-center gap-2 rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] px-3.5 py-2 text-sm font-medium text-[#283A35] hover:bg-[#E5EEE7]"
            >
              <FolderOpen className="h-4 w-4 text-[#3F806F]" aria-hidden="true" />
              Document Library
            </Link>
            <Link
              to="/health/timeline"
              className="inline-flex items-center gap-2 rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] px-3.5 py-2 text-sm font-medium text-[#283A35] hover:bg-[#E5EEE7]"
            >
              <CalendarClock className="h-4 w-4 text-[#3F806F]" aria-hidden="true" />
              Health Timeline
            </Link>
            <Link
              to="/health/trends"
              className="inline-flex items-center gap-2 rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] px-3.5 py-2 text-sm font-medium text-[#283A35] hover:bg-[#E5EEE7]"
            >
              <LineChart className="h-4 w-4 text-[#3F806F]" aria-hidden="true" />
              Health Trends
            </Link>
            <Link
              to="/health/copilot"
              className="inline-flex items-center gap-2 rounded-lg bg-[#3F806F] px-3.5 py-2 text-sm font-medium text-white hover:bg-[#356c5e]"
            >
              <BotMessageSquare className="h-4 w-4" aria-hidden="true" />
              Personal Copilot
            </Link>
          </>
        }
      />

      {profiles.length > 0 ? (
        <Card padding="sm" className="flex flex-wrap items-center justify-between gap-3 bg-[#F7F8F4]/70">
          <div className="flex flex-wrap items-center gap-2.5">
            <Users className="h-4 w-4 text-[#3F806F]" aria-hidden="true" />
            <div>
              <span className="text-xs font-semibold text-[#52645C]">
                Active health profile:{' '}
              </span>
              <span className="text-sm font-semibold text-[#283A35]">
                {activeProfile?.full_name ?? 'Select member'}
              </span>
              {activeProfile ? (
                <span className="ml-2 text-xs text-[#78847E]">
                  {formatProfileDemographics(activeProfile)}
                </span>
              ) : null}
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {activeProfile && <ShareButton profile={activeProfile} />}
            {profiles.length > 1 ? (
              <select
                aria-label="Filter dashboard by health profile"
                value={activeProfileId}
                onChange={(event) => setActiveProfileId(event.target.value)}
                className="rounded-lg border border-[#D8E0DA] bg-white px-3 py-1.5 text-sm text-[#283A35]"
              >
                {profiles.map((profile) => (
                  <option key={profile.id} value={profile.id}>
                    {profile.full_name} ({formatRelationshipLabel(profile.relationship)})
                  </option>
                ))}
              </select>
            ) : null}
            <Link
              to="/health/profiles"
              className="rounded-lg border border-[#D4E4DC] bg-white px-3 py-1.5 text-xs font-semibold text-[#3F806F] hover:bg-[#E5EEE7]"
            >
              Manage Family Members
            </Link>
          </div>
        </Card>
      ) : (
        <Card padding="sm" className="flex flex-wrap items-center justify-between gap-3">
          <span className="text-xs text-[#52645C]">
            Create a family health profile to keep documents and verified records isolated per person.
          </span>
          <Link
            to="/health/profiles"
            className="rounded-lg bg-[#3F806F] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#356c5e]"
          >
            Add Family Member
          </Link>
        </Card>
      )}

      {summaryQuery.isLoading ? (
        <LoadingState label="Loading health dashboard summary..." />
      ) : summaryQuery.isError ? (
        isUnauthenticatedError(summaryQuery.error) ? (
          <AuthRequiredState
            featureName="your health dashboard"
            onRetry={() => summaryQuery.refetch()}
          />
        ) : (
          <ErrorState
            message={extractApiErrorMessage(
              summaryQuery.error,
              'Failed to load dashboard summary.'
            )}
            onRetry={() => summaryQuery.refetch()}
          />
        )
      ) : !summary ? (
        <EmptyState
          title="Dashboard summary unavailable"
          description="No summary data was returned for your account."
        />
      ) : (
        <>
          {/* Summary KPI Cards */}
          <section aria-label="Dashboard summary metrics">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <MetricCard
                label="Verified Records"
                value={summary.total_verified_records}
                sublabel="Confirmed records in your history"
                icon={<CheckCircle2 className="h-4 w-4" aria-hidden="true" />}
              />
              <MetricCard
                label="Medical Documents"
                value={summary.total_medical_documents}
                sublabel="Documents linked to your profile"
                icon={<FileText className="h-4 w-4" aria-hidden="true" />}
              />
              <MetricCard
                label="Latest Report Date"
                value={
                  summary.latest_report_date
                    ? formatReportDate(summary.latest_report_date)
                    : 'None yet'
                }
                sublabel="Most recent verified report date"
                icon={<CalendarDays className="h-4 w-4" aria-hidden="true" />}
              />
              <MetricCard
                label="Recorded Statuses"
                value={statusEntries.length}
                sublabel="Distinct status categories"
                icon={<Activity className="h-4 w-4" aria-hidden="true" />}
              />
            </div>
          </section>

          {/* Status Summary & Quick Actions */}
          <div className="grid gap-6 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              <div className="mb-4 flex items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-semibold text-[#283A35]">
                    Status Summary
                  </h2>
                  <p className="text-xs text-[#78847E]">
                    Breakdown of verified records by recorded status.
                  </p>
                </div>
              </div>

              {statusEntries.length === 0 ? (
                <EmptyState
                  title="No status breakdown available"
                  description="Status counts will appear here once verified health records with recorded statuses are available."
                />
              ) : (
                <div className="grid gap-3 sm:grid-cols-2 md:grid-cols-3">
                  {statusEntries.map(([statusLabel, count]) => (
                    <div
                      key={statusLabel}
                      className="flex items-center justify-between rounded-lg border border-[#E5E9E5] bg-[#F7F8F4] px-4 py-3"
                    >
                      <span className="text-sm font-medium capitalize text-[#283A35]">
                        {statusLabel}
                      </span>
                      <span className="rounded-full bg-[#E5EEE7] px-2.5 py-0.5 text-xs font-semibold text-[#3F806F]">
                        {count}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </Card>

            <Card className="flex flex-col justify-between space-y-4">
              <div>
                <h2 className="text-base font-semibold text-[#283A35]">
                  Explore Your Records
                </h2>
                <p className="mt-1 text-xs text-[#78847E]">
                  Jump directly to chronological reports, comparisons, trends, or
                  source-backed Q&A.
                </p>
              </div>
              <div className="space-y-2">
                <Link
                  to="/health/timeline"
                  className="flex items-center justify-between rounded-lg border border-[#E5E9E5] bg-[#F7F8F4] px-3.5 py-2.5 text-sm font-medium text-[#283A35] hover:border-[#D4E4DC] hover:bg-[#E5EEE7]"
                >
                  <span className="inline-flex items-center gap-2">
                    <CalendarClock className="h-4 w-4 text-[#3F806F]" aria-hidden="true" />
                    Browse Health Timeline
                  </span>
                </Link>
                <Link
                  to="/health/comparison"
                  className="flex items-center justify-between rounded-lg border border-[#E5E9E5] bg-[#F7F8F4] px-3.5 py-2.5 text-sm font-medium text-[#283A35] hover:border-[#D4E4DC] hover:bg-[#E5EEE7]"
                >
                  <span className="inline-flex items-center gap-2">
                    <GitCompareArrows className="h-4 w-4 text-[#3F806F]" aria-hidden="true" />
                    Compare Two Reports
                  </span>
                </Link>
                <Link
                  to="/health/trends"
                  className="flex items-center justify-between rounded-lg border border-[#E5E9E5] bg-[#F7F8F4] px-3.5 py-2.5 text-sm font-medium text-[#283A35] hover:border-[#D4E4DC] hover:bg-[#E5EEE7]"
                >
                  <span className="inline-flex items-center gap-2">
                    <LineChart className="h-4 w-4 text-[#3F806F]" aria-hidden="true" />
                    View Numeric Trends
                  </span>
                </Link>
              </div>
            </Card>
          </div>

          {/* Uploaded Medical Documents & Confirmation Pipeline */}
          <Card className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold text-[#283A35]">
                  Uploaded Medical Documents
                </h2>
                <p className="text-xs text-[#78847E]">
                  Documents must finish extraction and be confirmed before their measurements become verified records.
                </p>
              </div>
              <Link
                to="/health/documents"
                className="text-xs font-semibold text-[#3F806F] hover:underline"
              >
                Open Document Library
              </Link>
            </div>

            <div className="flex flex-wrap gap-2 text-xs">
              <span className="rounded-full border border-[#D4E4DC] bg-[#E5EEE7] px-3 py-1 font-medium text-[#283A35]">
                Confirmed: {docStatusCounts.confirmed ?? 0}
              </span>
              <span className="rounded-full border border-amber-200 bg-amber-50 px-3 py-1 font-medium text-amber-900">
                Pending confirmation: {docStatusCounts.pending_confirmation ?? 0}
              </span>
              <span className="rounded-full border border-sky-200 bg-sky-50 px-3 py-1 font-medium text-sky-900">
                Pending extraction: {docStatusCounts.pending_extraction ?? 0}
              </span>
              {(docStatusCounts.failed ?? 0) > 0 ? (
                <span className="rounded-full border border-red-200 bg-red-50 px-3 py-1 font-medium text-red-800">
                  Failed: {docStatusCounts.failed}
                </span>
              ) : null}
            </div>

            {summary.total_medical_documents > 0 && summary.total_verified_records === 0 ? (
              <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
                You have {summary.total_medical_documents} uploaded document
                {summary.total_medical_documents === 1 ? '' : 's'}, but 0 verified records yet. Review and confirm extracted laboratory values (or retry pending extraction) below or in the{' '}
                <Link to="/health/documents" className="font-semibold underline">
                  Medical Document Library
                </Link>
                .
              </div>
            ) : null}

            {documentsQuery.isLoading ? (
              <p className="text-xs text-[#78847E]">Loading uploaded documents…</p>
            ) : documentsQuery.isError ? (
              <p role="alert" className="text-xs text-red-700">
                Could not load uploaded document details.
              </p>
            ) : documents.length === 0 ? (
              <EmptyState
                title="No documents uploaded yet"
                description="Upload a PDF, JPG, JPEG, or PNG medical report to extract and confirm health records."
              />
            ) : (
              <ul className="divide-y divide-[#E5E9E5] rounded-lg border border-[#E5E9E5]">
                {documents.slice(0, 5).map((doc) => (
                  <li
                    key={doc.id}
                    className="flex flex-col gap-2 px-4 py-3 sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="truncate text-sm font-medium text-[#283A35]">
                          {doc.display_name}
                        </span>
                        <span className="rounded bg-[#F7F8F4] px-1.5 py-0.5 text-[11px] font-semibold text-[#52645C] ring-1 ring-[#E5E9E5]">
                          {doc.file_format}
                        </span>
                        <span className="rounded-full border border-[#D4E4DC] bg-[#F7F8F4] px-2.5 py-0.5 text-[11px] font-medium text-[#283A35]">
                          {doc.lifecycle_stage}
                        </span>
                      </div>
                      <p className="mt-0.5 text-xs text-[#78847E]">
                        Original file: {doc.file_name} ·{' '}
                        {doc.document_type === 'prescription' ? 'Prescription' : 'Lab report'}
                        {doc.created_at ? ` · Uploaded ${formatDateTime(doc.created_at)}` : ''}
                        {doc.report_date ? ` · Report date ${formatReportDate(doc.report_date)}` : ''}
                        {` · ${doc.verified_record_count} verified`}
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      {doc.has_original_file ? (
                        <button
                          type="button"
                          onClick={() => setPreviewDoc(doc)}
                          className="inline-flex items-center gap-1 rounded-lg border border-[#E5E9E5] bg-white px-2.5 py-1.5 text-xs font-medium text-[#283A35] hover:bg-[#E5EEE7]"
                        >
                          <Eye className="h-3.5 w-3.5 text-[#3F806F]" aria-hidden="true" />
                          View
                        </button>
                      ) : null}
                      {doc.can_resume_review ? (
                        <Link
                          to={`/health/documents/new?documentId=${encodeURIComponent(doc.id)}`}
                          className="inline-flex items-center gap-1 rounded-lg bg-[#3F806F] px-2.5 py-1.5 text-xs font-semibold text-white hover:bg-[#356c5e]"
                        >
                          <FileCheck2 className="h-3.5 w-3.5" aria-hidden="true" />
                          Review & confirm
                        </Link>
                      ) : (
                        <Link
                          to={`/health/documents/new?documentId=${encodeURIComponent(doc.id)}`}
                          className="inline-flex items-center gap-1 rounded-lg border border-[#3F806F] px-2.5 py-1.5 text-xs font-semibold text-[#3F806F] hover:bg-[#E5EEE7]"
                        >
                          Open
                        </Link>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Card>

          {/* Recent Verified Records */}
          <Card>
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold text-[#283A35]">
                  Recent Verified Records
                </h2>
                <p className="text-xs text-[#78847E]">
                  Most recent verified measurements ordered by report date.
                </p>
              </div>
              <Link
                to="/health/timeline"
                className="text-xs font-semibold text-[#3F806F] hover:underline"
              >
                View all reports
              </Link>
            </div>

            {summary.recent_verified_records.length === 0 ? (
              <EmptyState
                title="No verified records yet"
                description="Verified health measurements will appear here once documents have been confirmed for your profile."
              />
            ) : (
              <div className="overflow-x-auto rounded-lg border border-[#E5E9E5]">
                <table className="min-w-full divide-y divide-[#E5E9E5] text-sm">
                  <thead className="bg-[#F7F8F4] text-left text-xs font-semibold tracking-wide text-[#78847E] uppercase">
                    <tr>
                      <th className="px-4 py-3">Test Name</th>
                      <th className="px-4 py-3">Value</th>
                      <th className="px-4 py-3">Reference Range</th>
                      <th className="px-4 py-3">Status</th>
                      <th className="px-4 py-3">Report Date</th>
                      <th className="px-4 py-3">Source Document</th>
                      <th className="px-4 py-3">Verification</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E5E9E5] bg-[#FFFFFF]">
                    {summary.recent_verified_records.map((record) => (
                      <tr key={record.id} className="hover:bg-[#F7F8F4]/70">
                        <td className="px-4 py-3 font-medium text-[#283A35]">
                          {record.test_name || 'Unnamed test'}
                        </td>
                        <td className="px-4 py-3 text-[#283A35]">
                          {record.value != null
                            ? `${record.value}${record.unit ? ` ${record.unit}` : ''}`
                            : 'Not provided'}
                        </td>
                        <td className="px-4 py-3 text-[#78847E]">
                          {formatReferenceRange(record.reference_range)}
                        </td>
                        <td className="px-4 py-3">
                          <span className="rounded-full bg-[#E5EEE7] px-2.5 py-0.5 text-xs font-medium text-[#283A35]">
                            {record.status || 'Unavailable'}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-[#78847E]">
                          {formatReportDate(record.report_date)}
                        </td>
                        <td className="px-4 py-3 text-[#78847E]">
                          <div
                            className="max-w-[220px] truncate font-medium text-[#283A35]"
                            title={record.source_document.display_name || record.source_document.file_name || undefined}
                          >
                            {record.source_document.display_name ||
                              record.source_document.file_name ||
                              'Unnamed document'}
                          </div>
                          {record.source_document.file_name &&
                          record.source_document.display_name &&
                          record.source_document.display_name !== record.source_document.file_name ? (
                            <div
                              className="max-w-[220px] truncate text-xs text-[#78847E]"
                              title={record.source_document.file_name}
                            >
                              Original file: {record.source_document.file_name}
                            </div>
                          ) : null}
                          {record.source_document.document_type ? (
                            <div className="text-xs text-[#78847E]/80">
                              {record.source_document.document_type}
                            </div>
                          ) : null}
                        </td>
                        <td className="px-4 py-3">
                          <StatusBadge status="verified" />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </>
      )}
      <DocumentPreviewModal
        documentId={previewDoc?.id ?? null}
        displayName={previewDoc?.display_name}
        fileName={previewDoc?.file_name ?? ''}
        fileFormat={previewDoc?.file_format}
        onClose={() => setPreviewDoc(null)}
      />
    </div>
  );
}
