import { Link } from 'react-router-dom';
import {
  Activity,
  BotMessageSquare,
  CalendarClock,
  CalendarDays,
  CheckCircle2,
  FileText,
  FileUp,
  GitCompareArrows,
  LineChart,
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
import { MetricCard } from '../components/MetricCard';
import {
  formatReferenceRange,
  formatReportDate,
} from '../components/recordDisplayUtils';
import { useHealthDashboard } from '../hooks/useHealthDashboard';
import {
  extractApiErrorMessage,
  isUnauthenticatedError,
} from '../services/healthIntelligenceService';

export function HealthDashboardPage() {
  useDocumentTitle('Health Dashboard');
  const summaryQuery = useHealthDashboard(10);
  const summary = summaryQuery.data;
  const statusEntries = summary
    ? Object.entries(summary.counts_by_status)
    : [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Health Dashboard"
        subtitle="Overview of your verified health records, source documents, and status breakdown."
        actions={
          <>
            <Link
              to="/health/documents/new"
              className="inline-flex items-center gap-2 rounded-lg bg-[#3F806F] px-3.5 py-2 text-sm font-medium text-white hover:bg-[#356c5e]"
            >
              <FileUp className="h-4 w-4" aria-hidden="true" />
              Upload Medical PDF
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
                          <div className="max-w-[200px] truncate" title={record.source_document.file_name ?? undefined}>
                            {record.source_document.file_name || 'Unnamed document'}
                          </div>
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
    </div>
  );
}
