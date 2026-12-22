import { useMemo, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  CalendarDays,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  FileText,
  Filter,
  GitCompareArrows,
  ListFilter,
  RotateCcw,
} from 'lucide-react';
import { Link } from 'react-router-dom';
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
  useActiveProfile,
} from '../context/ActiveProfileContext';
import { ReportComparisonFeature } from '../components/ReportComparisonFeature';
import { documentWorkflow } from '../services/documentService';
import {
  formatReferenceRange,
  formatReportDate,
} from '../components/recordDisplayUtils';
import {
  extractApiErrorMessage,
  fetchVerifiedTimelineReports,
  isUnauthenticatedError,
  type TimelineReport,
  type VerifiedHealthRecord,
} from '../services/healthIntelligenceService';

const REPORTS_PER_PAGE = 10;
const EMPTY_REPORTS: TimelineReport[] = [];

function ReportDetails({ records }: { records: VerifiedHealthRecord[] }) {
  if (records.length === 0) {
    return (
      <p className="rounded-lg bg-[#F7F8F4] px-3 py-4 text-sm text-[#78847E]">
        No verified test results are available for this document.
      </p>
    );
  }

  return (
    <ul className="divide-y divide-[#E5E9E5] rounded-lg border border-[#E5E9E5]">
      {records.map((record) => (
        <li
          key={record.id}
          className="grid gap-2 px-4 py-3 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center"
        >
          <div className="min-w-0">
            <p className="text-sm font-medium text-[#283A35]">
              {record.test_name || 'Unnamed test'}
            </p>
            <p className="mt-1 text-xs text-[#78847E]">
              Value:{' '}
              <span className="font-medium text-[#283A35]">
                {record.value ?? 'Not provided'}
                {record.unit ? ` ${record.unit}` : ''}
              </span>
              <span className="mx-2 text-[#D4E4DC]">·</span>
              Reference range:{' '}
              <span className="font-medium text-[#283A35]">
                {formatReferenceRange(record.reference_range)}
              </span>
            </p>
          </div>
          <span className="w-fit rounded-full bg-[#E5EEE7] px-2.5 py-1 text-xs font-medium text-[#283A35]">
            {record.status || 'Status unavailable'}
          </span>
        </li>
      ))}
    </ul>
  );
}

function ReportCard({ report }: { report: TimelineReport }) {
  const [expanded, setExpanded] = useState(false);
  const [reportDate, setReportDate] = useState(report.reportDate?.slice(0, 10) ?? '');
  const [savingDate, setSavingDate] = useState(false);
  const [dateMessage, setDateMessage] = useState('');
  const queryClient = useQueryClient();

  const saveReportDate = async () => {
    if (!reportDate || savingDate) return;
    setSavingDate(true);
    setDateMessage('');
    try {
      await documentWorkflow.saveReportDate(report.id, reportDate);
      await queryClient.invalidateQueries({
        queryKey: ['health-intelligence', 'verified-timeline-reports'],
      });
      setDateMessage('Report date saved. Comparison is now available when another dated report exists.');
    } catch {
      setDateMessage('The report date could not be saved. Check the date and try again.');
    } finally {
      setSavingDate(false);
    }
  };

  return (
    <Card className="space-y-4">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0 space-y-2">
          <h2 className="break-words text-base font-semibold text-[#283A35]">
            {report.documentName}
          </h2>
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1.5 rounded-md bg-[#E5EEE7] px-2.5 py-1 text-xs font-medium text-[#283A35]">
              <FileText className="h-3.5 w-3.5 text-[#3F806F]" aria-hidden="true" />
              {report.documentType?.trim() || 'Document type unavailable'}
            </span>
            <span className="inline-flex items-center gap-1.5 text-xs text-[#78847E]">
              <CalendarDays className="h-3.5 w-3.5 text-[#3F806F]" aria-hidden="true" />
              Report date: {formatReportDate(report.reportDate)}
            </span>
            <span className="rounded-md bg-[#F7F8F4] px-2.5 py-1 text-xs font-medium text-[#283A35] ring-1 ring-[#E5E9E5]">
              {report.results.length}{' '}
              {report.results.length === 1 ? 'verified result' : 'verified results'}
            </span>
          </div>
        </div>
        <StatusBadge status="verified" />
      </div>

      <div className="flex items-center justify-between gap-3 border-t border-[#E5E9E5] pt-3">
        <p
          className="truncate text-xs text-[#78847E]"
          title={report.originalFileName || report.documentName}
        >
          Original file: {report.originalFileName || report.documentName}
        </p>
        <button
          type="button"
          aria-expanded={expanded}
          onClick={() => setExpanded((open) => !open)}
          className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-[#D4E4DC] bg-[#FFFFFF] px-3 py-2 text-sm font-medium text-[#3F806F] hover:bg-[#E5EEE7] focus:outline-none focus:ring-2 focus:ring-[#3F806F]/30"
        >
          {expanded ? 'Hide Details' : 'View Details'}
          <ChevronDown
            className={`h-4 w-4 transition-transform ${expanded ? 'rotate-180' : ''}`}
            aria-hidden="true"
          />
        </button>
      </div>
      <div className="rounded-lg border border-[#E5E9E5] bg-[#F7F8F4] p-3">
        <label htmlFor={`report-date-${report.id}`} className="block text-xs font-semibold text-[#52645C]">
          Correct report date
        </label>
        <p className="mt-1 text-xs text-[#78847E]">
          Use the date printed on the report. No upload date is substituted.
        </p>
        <div className="mt-2 flex flex-wrap items-end gap-2">
          <input
            id={`report-date-${report.id}`}
            type="date"
            value={reportDate}
            onChange={(event) => setReportDate(event.target.value)}
            className="rounded-lg border border-[#D8E0DA] bg-white px-3 py-2 text-sm text-[#283A35]"
          />
          <button
            type="button"
            onClick={() => void saveReportDate()}
            disabled={!reportDate || savingDate}
            className="rounded-lg border border-[#3F806F] px-3 py-2 text-xs font-semibold text-[#3F806F] hover:bg-white disabled:cursor-not-allowed disabled:opacity-50"
          >
            {savingDate ? 'Saving…' : 'Save date'}
          </button>
        </div>
        {dateMessage ? <p role="status" className="mt-2 text-xs text-[#52645C]">{dateMessage}</p> : null}
      </div>
      {expanded ? <ReportDetails records={report.results} /> : null}
    </Card>
  );
}

export function HealthTimelinePage() {
  useDocumentTitle('Health Timeline');
  const { activeProfileId, activeProfile } = useActiveProfile();
  const [activeView, setActiveView] = useState<'timeline' | 'compare'>('timeline');
  const [filtersOpen, setFiltersOpen] = useState(true);
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [documentType, setDocumentType] = useState('all');
  const [offset, setOffset] = useState(0);

  const reportsQuery = useQuery({
    queryKey: ['health-intelligence', 'verified-timeline-reports', activeProfileId || 'all'],
    queryFn: () => fetchVerifiedTimelineReports(activeProfileId || undefined),
  });

  const reports = reportsQuery.data ?? EMPTY_REPORTS;
  const documentTypes = useMemo(
    () =>
      [
        ...new Set(
          reports
            .map((report) => report.documentType?.trim())
            .filter((type): type is string => Boolean(type))
        ),
      ].sort((a, b) => a.localeCompare(b)),
    [reports]
  );

  const filteredReports = useMemo(
    () =>
      reports.filter((report) => {
        const date = report.reportDate?.slice(0, 10) ?? '';
        if (startDate && (!date || date < startDate)) return false;
        if (endDate && (!date || date > endDate)) return false;
        if (documentType !== 'all' && report.documentType !== documentType) {
          return false;
        }
        return true;
      }),
    [reports, startDate, endDate, documentType]
  );

  const pageCount = Math.max(
    1,
    Math.ceil(filteredReports.length / REPORTS_PER_PAGE)
  );
  const currentPage = Math.min(
    Math.floor(offset / REPORTS_PER_PAGE),
    pageCount - 1
  );
  const visibleReports = filteredReports.slice(
    currentPage * REPORTS_PER_PAGE,
    (currentPage + 1) * REPORTS_PER_PAGE
  );
  const hasFilters = Boolean(startDate || endDate || documentType !== 'all');

  const resetFilters = () => {
    setStartDate('');
    setEndDate('');
    setDocumentType('all');
    setOffset(0);
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Health Timeline"
        subtitle={
          activeProfile
            ? `Chronological verified health reports for ${activeProfile.full_name} (${formatProfileDemographics(activeProfile)}).`
            : 'Chronological verified health reports grouped by source document.'
        }
        actions={
          <Link
            to="/health/copilot"
            className="rounded-lg bg-[#3F806F] px-3.5 py-2 text-sm font-medium text-white hover:bg-[#356c5e]"
          >
            Ask Copilot
          </Link>
        }
      />

      <nav
        role="tablist"
        aria-label="Health timeline views"
        className="inline-flex flex-wrap rounded-xl border border-[#E5E9E5] bg-[#FFFFFF] p-1"
      >
        <button
          type="button"
          role="tab"
          aria-selected={activeView === 'timeline'}
          onClick={() => setActiveView('timeline')}
          className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium ${
            activeView === 'timeline'
              ? 'bg-[#3F806F] text-white'
              : 'text-[#78847E] hover:bg-[#F7F8F4] hover:text-[#283A35]'
          }`}
        >
          <ListFilter className="h-4 w-4" aria-hidden="true" />
          Health Timeline
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeView === 'compare'}
          onClick={() => setActiveView('compare')}
          className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium ${
            activeView === 'compare'
              ? 'bg-[#3F806F] text-white'
              : 'text-[#78847E] hover:bg-[#F7F8F4] hover:text-[#283A35]'
          }`}
        >
          <GitCompareArrows className="h-4 w-4" aria-hidden="true" />
          Compare Reports
        </button>
      </nav>

      {activeView === 'timeline' ? (
        <>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-semibold text-[#283A35]">
                Verified reports
              </h2>
              <p className="mt-0.5 text-xs text-[#78847E]">
                {filteredReports.length}{' '}
                {filteredReports.length === 1 ? 'report' : 'reports'}
              </p>
            </div>
            <button
              type="button"
              aria-expanded={filtersOpen}
              aria-controls="timeline-filter-panel"
              onClick={() => setFiltersOpen((open) => !open)}
              className="inline-flex items-center gap-2 rounded-lg border border-[#D4E4DC] bg-[#FFFFFF] px-3.5 py-2 text-sm font-medium text-[#3F806F] hover:bg-[#E5EEE7] focus:outline-none focus:ring-2 focus:ring-[#3F806F]/30"
            >
              <Filter className="h-4 w-4" aria-hidden="true" />
              {filtersOpen ? 'Hide Filters' : 'Show Filters'}
              {hasFilters ? ' · Active' : ''}
            </button>
          </div>

          {filtersOpen ? (
            <section
              id="timeline-filter-panel"
              className="grid gap-4 rounded-xl border border-[#E5E9E5] bg-[#FFFFFF] p-5 sm:grid-cols-3"
            >
              <div>
                <label
                  htmlFor="timeline-start-date"
                  className="mb-1.5 block text-xs font-medium text-[#283A35]"
                >
                  From report date
                </label>
                <input
                  id="timeline-start-date"
                  type="date"
                  value={startDate}
                  onChange={(event) => {
                    setStartDate(event.target.value);
                    setOffset(0);
                  }}
                  className="w-full rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] px-3 py-2 text-sm text-[#283A35] focus:border-[#3F806F] focus:outline-none focus:ring-2 focus:ring-[#3F806F]/20"
                />
              </div>
              <div>
                <label
                  htmlFor="timeline-end-date"
                  className="mb-1.5 block text-xs font-medium text-[#283A35]"
                >
                  Through report date
                </label>
                <input
                  id="timeline-end-date"
                  type="date"
                  value={endDate}
                  onChange={(event) => {
                    setEndDate(event.target.value);
                    setOffset(0);
                  }}
                  className="w-full rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] px-3 py-2 text-sm text-[#283A35] focus:border-[#3F806F] focus:outline-none focus:ring-2 focus:ring-[#3F806F]/20"
                />
              </div>
              <div>
                <label
                  htmlFor="timeline-document-type"
                  className="mb-1.5 block text-xs font-medium text-[#283A35]"
                >
                  Document type
                </label>
                <select
                  id="timeline-document-type"
                  value={documentType}
                  onChange={(event) => {
                    setDocumentType(event.target.value);
                    setOffset(0);
                  }}
                  className="w-full rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] px-3 py-2 text-sm text-[#283A35] focus:border-[#3F806F] focus:outline-none focus:ring-2 focus:ring-[#3F806F]/20"
                >
                  <option value="all">All document types</option>
                  {documentTypes.map((type) => (
                    <option key={type} value={type}>
                      {type}
                    </option>
                  ))}
                </select>
              </div>
              {hasFilters ? (
                <div className="sm:col-span-3">
                  <button
                    type="button"
                    onClick={resetFilters}
                    className="inline-flex items-center gap-1.5 text-xs font-medium text-[#3F806F] hover:underline"
                  >
                    <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                    Clear filters
                  </button>
                </div>
              ) : null}
            </section>
          ) : null}
        </>
      ) : null}

      {reportsQuery.isLoading ? (
        <LoadingState label="Loading verified health reports..." />
      ) : null}

      {reportsQuery.isError ? (
        isUnauthenticatedError(reportsQuery.error) ? (
          <AuthRequiredState
            featureName="your health timeline"
            onRetry={() => reportsQuery.refetch()}
          />
        ) : (
          <ErrorState
            message={extractApiErrorMessage(
              reportsQuery.error,
              'Unable to load verified health reports.'
            )}
            onRetry={() => reportsQuery.refetch()}
          />
        )
      ) : null}

      {activeView === 'timeline' &&
      reportsQuery.isSuccess &&
      filteredReports.length === 0 ? (
        <EmptyState
          title={
            reports.length === 0
              ? 'No verified reports yet'
              : 'No reports match these filters'
          }
          description={
            reports.length === 0
              ? 'Verified reports will appear here when available for your account.'
              : 'Adjust the report date range or document type to see more results.'
          }
          action={
            hasFilters ? (
              <button
                type="button"
                onClick={resetFilters}
                className="rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] px-3.5 py-2 text-sm font-medium text-[#283A35] hover:bg-[#E5EEE7]"
              >
                Clear filters
              </button>
            ) : undefined
          }
        />
      ) : null}

      {activeView === 'timeline' &&
      reportsQuery.isSuccess &&
      filteredReports.length > 0 ? (
        <>
          <div className="space-y-4">
            {visibleReports.map((report) => (
              <ReportCard key={report.id} report={report} />
            ))}
          </div>

          <nav
            aria-label="Health report pages"
            className="flex items-center justify-between rounded-xl border border-[#E5E9E5] bg-[#FFFFFF] px-4 py-3"
          >
            <button
              type="button"
              disabled={currentPage === 0}
              onClick={() =>
                setOffset(Math.max(0, (currentPage - 1) * REPORTS_PER_PAGE))
              }
              className="inline-flex items-center gap-1 rounded-lg px-3 py-2 text-sm font-medium text-[#283A35] hover:bg-[#E5EEE7] disabled:cursor-not-allowed disabled:opacity-40"
            >
              <ChevronLeft className="h-4 w-4" aria-hidden="true" />
              Previous
            </button>
            <span className="text-xs font-medium text-[#78847E]">
              Page {currentPage + 1} of {pageCount}
            </span>
            <button
              type="button"
              disabled={currentPage + 1 >= pageCount}
              onClick={() => setOffset((currentPage + 1) * REPORTS_PER_PAGE)}
              className="inline-flex items-center gap-1 rounded-lg px-3 py-2 text-sm font-medium text-[#283A35] hover:bg-[#E5EEE7] disabled:cursor-not-allowed disabled:opacity-40"
            >
              Next
              <ChevronRight className="h-4 w-4" aria-hidden="true" />
            </button>
          </nav>
        </>
      ) : null}

      {activeView === 'compare' && reportsQuery.isSuccess ? (
        <ReportComparisonFeature reports={reports} />
      ) : null}
    </div>
  );
}
