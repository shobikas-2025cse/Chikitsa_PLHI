import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { CalendarDays, ChevronDown, ChevronLeft, ChevronRight, FileText, Filter, GitCompareArrows, ListFilter, RotateCcw } from 'lucide-react';
import { Link } from 'react-router-dom';
import { Card, EmptyState, ErrorState, LoadingState, PageHeader, StatusBadge } from '../../../components';
import { isAuthenticationRequired } from '../../../auth/accessTokenProvider';
import { useDocumentTitle } from '../../../hooks/useDocumentTitle';
import { fetchVerifiedTimelineReports } from '../services/healthIntelligenceService';
import type { TimelineReport, VerifiedHealthRecord } from '../services/healthIntelligenceService';
import { ReportComparisonFeature } from '../components/ReportComparisonFeature';

const REPORTS_PER_PAGE = 10;
const EMPTY_REPORTS: TimelineReport[] = [];

function getErrorMessage(error: unknown): string {
  if (error instanceof Error) return error.message;
  if (typeof error === 'object' && error !== null && 'message' in error && typeof error.message === 'string') {
    return error.message;
  }
  return 'Unable to load verified health reports.';
}

function formatReportDate(value: string | null): string {
  if (!value) return 'Date unavailable';
  const date = new Date(`${value.slice(0, 10)}T00:00:00`);
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' });
}

function formatReferenceRange(record: VerifiedHealthRecord): string {
  const { min, max } = record.reference_range;
  if (min == null && max == null) return 'Not provided';
  if (min == null) return `≤ ${max}`;
  if (max == null) return `≥ ${min}`;
  return `${min} – ${max}`;
}

function ReportDetails({ records }: { records: VerifiedHealthRecord[] }) {
  if (records.length === 0) {
    return <p className="rounded-lg bg-slate-50 px-3 py-4 text-sm text-slate-600">No verified test results are available for this document.</p>;
  }

  return (
    <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
      {records.map((record) => (
        <li key={record.id} className="grid gap-2 px-4 py-3 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center">
          <div className="min-w-0">
            <p className="text-sm font-medium text-slate-900">{record.test_name || 'Unnamed test'}</p>
            <p className="mt-1 text-xs text-slate-600">
              Value: <span className="font-medium text-slate-800">{record.value ?? 'Not provided'}{record.unit ? ` ${record.unit}` : ''}</span>
              <span className="mx-2 text-slate-300">·</span>
              Reference range: <span className="font-medium text-slate-800">{formatReferenceRange(record)}</span>
            </p>
          </div>
          <span className="w-fit rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-700">
            {record.status || 'Status unavailable'}
          </span>
        </li>
      ))}
    </ul>
  );
}

function ReportCard({ report }: { report: TimelineReport }) {
  const [expanded, setExpanded] = useState(false);
  return (
    <Card className="space-y-4">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0 space-y-2">
          <h2 className="break-words text-base font-semibold text-slate-900">{report.documentName}</h2>
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1.5 rounded-md bg-teal-50 px-2.5 py-1 text-xs font-medium text-teal-800">
              <FileText className="h-3.5 w-3.5" aria-hidden="true" />
              {report.documentType?.trim() || 'Document type unavailable'}
            </span>
            <span className="inline-flex items-center gap-1.5 text-xs text-slate-600">
              <CalendarDays className="h-3.5 w-3.5 text-slate-500" aria-hidden="true" />
              Report date: {formatReportDate(report.reportDate)}
            </span>
            <span className="rounded-md bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-700">
              {report.results.length} {report.results.length === 1 ? 'verified result' : 'verified results'}
            </span>
          </div>
        </div>
        <StatusBadge status="verified" />
      </div>

      <div className="flex items-center justify-between gap-3 border-t border-slate-100 pt-3">
        <p className="truncate text-xs text-slate-500" title={report.documentName}>Source document: {report.documentName}</p>
        <button
          type="button"
          aria-expanded={expanded}
          onClick={() => setExpanded((open) => !open)}
          className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-teal-200 bg-white px-3 py-2 text-sm font-medium text-teal-800 hover:bg-teal-50 focus:outline-none focus:ring-2 focus:ring-teal-500/30"
        >
          {expanded ? 'Hide Details' : 'View Details'}
          <ChevronDown className={`h-4 w-4 transition-transform ${expanded ? 'rotate-180' : ''}`} aria-hidden="true" />
        </button>
      </div>
      {expanded ? <ReportDetails records={report.results} /> : null}
    </Card>
  );
}

export function HealthTimelinePage() {
  useDocumentTitle('Health Timeline');
  const [activeView, setActiveView] = useState<'timeline' | 'compare'>('timeline');
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [documentType, setDocumentType] = useState('all');
  const [offset, setOffset] = useState(0);
  const reportsQuery = useQuery({
    queryKey: ['health-intelligence', 'verified-timeline-reports'],
    queryFn: fetchVerifiedTimelineReports,
  });

  const reports = reportsQuery.data ?? EMPTY_REPORTS;
  const documentTypes = useMemo(
    () => [...new Set(reports.map((report) => report.documentType?.trim()).filter((type): type is string => Boolean(type)))].sort((a, b) => a.localeCompare(b)),
    [reports]
  );
  const filteredReports = useMemo(() => reports.filter((report) => {
    const date = report.reportDate?.slice(0, 10) ?? '';
    if (startDate && (!date || date < startDate)) return false;
    if (endDate && (!date || date > endDate)) return false;
    if (documentType !== 'all' && report.documentType !== documentType) return false;
    return true;
  }), [reports, startDate, endDate, documentType]);
  const pageCount = Math.max(1, Math.ceil(filteredReports.length / REPORTS_PER_PAGE));
  const currentPage = Math.min(Math.floor(offset / REPORTS_PER_PAGE), pageCount - 1);
  const visibleReports = filteredReports.slice(currentPage * REPORTS_PER_PAGE, (currentPage + 1) * REPORTS_PER_PAGE);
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
        subtitle="Verified reports arranged by the date shown on each source document."
        actions={<Link to="/health/copilot" className="rounded-lg bg-teal-700 px-3.5 py-2 text-sm font-medium text-white hover:bg-teal-800">Ask Copilot</Link>}
      />

      <nav role="tablist" aria-label="Health timeline views" className="inline-flex flex-wrap rounded-xl border border-slate-200 bg-white p-1">
        <button type="button" role="tab" aria-selected={activeView === 'timeline'} onClick={() => setActiveView('timeline')} className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium ${activeView === 'timeline' ? 'bg-teal-700 text-white' : 'text-slate-700 hover:bg-slate-50'}`}>
          <ListFilter className="h-4 w-4" aria-hidden="true" />Health Timeline
        </button>
        <button type="button" role="tab" aria-selected={activeView === 'compare'} onClick={() => setActiveView('compare')} className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium ${activeView === 'compare' ? 'bg-teal-700 text-white' : 'text-slate-700 hover:bg-slate-50'}`}>
          <GitCompareArrows className="h-4 w-4" aria-hidden="true" />Compare Reports
        </button>
      </nav>

      {activeView === 'timeline' ? <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">Verified reports</h2>
          <p className="mt-0.5 text-xs text-slate-600">{filteredReports.length} {filteredReports.length === 1 ? 'report' : 'reports'}</p>
        </div>
        <button
          type="button"
          aria-expanded={filtersOpen}
          aria-controls="timeline-filter-panel"
          onClick={() => setFiltersOpen((open) => !open)}
          className="inline-flex items-center gap-2 rounded-lg border border-teal-200 bg-white px-3.5 py-2 text-sm font-medium text-teal-800 hover:bg-teal-50 focus:outline-none focus:ring-2 focus:ring-teal-500/30"
        >
          <Filter className="h-4 w-4" aria-hidden="true" />
          Filters{hasFilters ? ' · Active' : ''}
        </button>
      </div>

      {filtersOpen ? (
        <section id="timeline-filter-panel" className="grid gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-xs sm:grid-cols-3">
          <div>
            <label htmlFor="timeline-start-date" className="mb-1.5 block text-xs font-medium text-slate-700">From report date</label>
            <input id="timeline-start-date" type="date" value={startDate} onChange={(event) => { setStartDate(event.target.value); setOffset(0); }} className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-600/20" />
          </div>
          <div>
            <label htmlFor="timeline-end-date" className="mb-1.5 block text-xs font-medium text-slate-700">Through report date</label>
            <input id="timeline-end-date" type="date" value={endDate} onChange={(event) => { setEndDate(event.target.value); setOffset(0); }} className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-600/20" />
          </div>
          <div>
            <label htmlFor="timeline-document-type" className="mb-1.5 block text-xs font-medium text-slate-700">Document type</label>
            <select id="timeline-document-type" value={documentType} onChange={(event) => { setDocumentType(event.target.value); setOffset(0); }} className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-600/20">
              <option value="all">All document types</option>
              {documentTypes.map((type) => <option key={type} value={type}>{type}</option>)}
            </select>
          </div>
          {hasFilters ? <div className="sm:col-span-3"><button type="button" onClick={resetFilters} className="inline-flex items-center gap-1.5 text-xs font-medium text-teal-800 hover:text-teal-900"><RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />Clear filters</button></div> : null}
        </section>
      ) : null}
      </> : null}

      {reportsQuery.isLoading ? <LoadingState label="Loading verified health reports..." /> : null}
      {reportsQuery.isError ? (
        <ErrorState
          title={isAuthenticationRequired(reportsQuery.error) ? 'Authentication required' : undefined}
          message={isAuthenticationRequired(reportsQuery.error)
            ? 'Sign in with your Chikitsa account to view your private health timeline. No records were requested without an authenticated session.'
            : getErrorMessage(reportsQuery.error)}
          onRetry={() => reportsQuery.refetch()}
        />
      ) : null}
      {activeView === 'timeline' && reportsQuery.isSuccess && filteredReports.length === 0 ? (
        <EmptyState
          title={reports.length === 0 ? 'No verified reports yet' : 'No reports match these filters'}
          description={reports.length === 0 ? 'Verified reports will appear here when available for your account.' : 'Adjust the report date range or document type to see more results.'}
          action={hasFilters ? <button type="button" onClick={resetFilters} className="rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50">Clear filters</button> : undefined}
        />
      ) : null}
      {activeView === 'timeline' && reportsQuery.isSuccess && filteredReports.length > 0 ? (
        <>
          <div className="space-y-4">{visibleReports.map((report) => <ReportCard key={report.id} report={report} />)}</div>
          <nav aria-label="Health report pages" className="flex items-center justify-between rounded-xl border border-slate-200 bg-white px-4 py-3">
            <button type="button" disabled={currentPage === 0} onClick={() => setOffset(Math.max(0, (currentPage - 1) * REPORTS_PER_PAGE))} className="inline-flex items-center gap-1 rounded-lg px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"><ChevronLeft className="h-4 w-4" aria-hidden="true" />Previous</button>
            <span className="text-xs font-medium text-slate-600">Page {currentPage + 1} of {pageCount}</span>
            <button type="button" disabled={currentPage + 1 >= pageCount} onClick={() => setOffset((currentPage + 1) * REPORTS_PER_PAGE)} className="inline-flex items-center gap-1 rounded-lg px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40">Next<ChevronRight className="h-4 w-4" aria-hidden="true" /></button>
          </nav>
        </>
      ) : null}
      {activeView === 'compare' && reportsQuery.isSuccess ? <ReportComparisonFeature reports={reports} /> : null}
    </div>
  );
}
