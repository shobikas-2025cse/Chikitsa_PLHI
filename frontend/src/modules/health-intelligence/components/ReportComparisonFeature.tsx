import { useMemo, useState } from 'react';
import { ArrowDownRight, ArrowUpRight, Check, GitCompareArrows, Minus, OctagonAlert } from 'lucide-react';
import { Card, EmptyState, StatusBadge } from '../../../components';
import type { TimelineReport, VerifiedHealthRecord } from '../services/healthIntelligenceService';
import { compareReports, type ComparisonDirection, type ComparisonKind, type ReportComparisonRow } from '../services/reportComparison';

interface ReportComparisonFeatureProps {
  reports: TimelineReport[];
}

function formatDate(value: string | null): string {
  if (!value) return 'Date unavailable';
  const date = new Date(`${value.slice(0, 10)}T00:00:00`);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' });
}

function reportOptionLabel(report: TimelineReport): string {
  return `${report.documentName} · ${report.documentType || 'Type unavailable'} · ${formatDate(report.reportDate)}`;
}

function renderValue(record: VerifiedHealthRecord | undefined): string {
  if (!record) return 'Not recorded';
  return `${record.value ?? 'Value unavailable'}${record.unit ? ` ${record.unit}` : ''}`;
}

function renderRange(record: VerifiedHealthRecord | undefined): string {
  if (!record) return 'Not recorded';
  const { min, max } = record.reference_range;
  if (min == null && max == null) return 'Not provided';
  if (min == null) return `≤ ${max}`;
  if (max == null) return `≥ ${min}`;
  return `${min} – ${max}`;
}

function directionLabel(direction: ComparisonDirection | undefined): string {
  switch (direction) {
    case 'increased': return 'Increased';
    case 'decreased': return 'Decreased';
    case 'unchanged': return 'Unchanged';
    default: return 'Change unavailable';
  }
}

function kindLabel(kind: ComparisonKind): string {
  switch (kind) {
    case 'unit_mismatch': return 'Units differ · not compared';
    case 'previous_only': return 'Only in previous report';
    case 'latest_only': return 'Only in latest report';
    case 'ambiguous': return 'Multiple results · not matched';
    default: return 'Matched test';
  }
}

function ResultSide({ label, record }: { label: string; record: VerifiedHealthRecord | undefined }) {
  return (
    <div className="rounded-lg bg-slate-50 p-3">
      <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">{label}</p>
      {record ? (
        <>
          <p className="mt-1 text-sm font-semibold text-slate-900">{renderValue(record)}</p>
          <p className="mt-1 text-xs text-slate-600">Reference: {renderRange(record)}</p>
          <p className="mt-1 text-xs text-slate-600">Status: {record.status || 'Not provided'}</p>
        </>
      ) : <p className="mt-1 text-sm text-slate-500">Not recorded</p>}
    </div>
  );
}

function ComparisonResultRow({ row }: { row: ReportComparisonRow }) {
  const previous = row.previous.length === 1 ? row.previous[0] : undefined;
  const latest = row.latest.length === 1 ? row.latest[0] : undefined;
  const direction = row.kind === 'matched' ? directionLabel(row.direction) : kindLabel(row.kind);
  const DirectionIcon = row.direction === 'increased' ? ArrowUpRight : row.direction === 'decreased' ? ArrowDownRight : row.direction === 'unchanged' ? Minus : row.kind === 'matched' ? OctagonAlert : Check;

  return (
    <article className="rounded-xl border border-slate-200 bg-white p-4 sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h3 className="text-sm font-semibold text-slate-900">{row.testName}</h3>
        <span className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-medium ${row.kind === 'matched' ? 'border-teal-200 bg-teal-50 text-teal-800' : 'border-amber-200 bg-amber-50 text-amber-900'}`}>
          <DirectionIcon className="h-3.5 w-3.5" aria-hidden="true" />{direction}
          {row.absoluteDifference !== undefined ? ` · Absolute difference ${row.absoluteDifference}${previous?.unit ? ` ${previous.unit}` : ''}` : ''}
        </span>
      </div>
      {row.kind === 'ambiguous' ? (
        <p className="mt-2 text-xs text-slate-600">This test name appears more than once in at least one report, so results were left unmatched to avoid an unreliable comparison.</p>
      ) : null}
      <div className="mt-3 grid gap-2 sm:grid-cols-2">
        <ResultSide label="Previous report" record={previous} />
        <ResultSide label="Latest report" record={latest} />
      </div>
      {row.kind === 'ambiguous' ? (
        <div className="mt-3 grid gap-3 text-xs text-slate-600 sm:grid-cols-2">
          <div><p className="mb-1 font-medium">Previous results</p>{row.previous.map((record) => <p key={record.id}>{renderValue(record)} · {record.status || 'Status unavailable'}</p>)}</div>
          <div><p className="mb-1 font-medium">Latest results</p>{row.latest.map((record) => <p key={record.id}>{renderValue(record)} · {record.status || 'Status unavailable'}</p>)}</div>
        </div>
      ) : null}
    </article>
  );
}

export function ReportComparisonFeature({ reports }: ReportComparisonFeatureProps) {
  const [latestId, setLatestId] = useState(reports[0]?.id ?? '');
  const [previousId, setPreviousId] = useState(reports[1]?.id ?? '');
  const [hasCompared, setHasCompared] = useState(false);
  const [selectionError, setSelectionError] = useState('');
  const latest = reports.find((report) => report.id === latestId) ?? null;
  const previous = reports.find((report) => report.id === previousId) ?? null;
  const comparisonRows = useMemo(
    () => hasCompared && previous && latest ? compareReports(previous, latest) : [],
    [hasCompared, previous, latest]
  );
  const canCompare = reports.length >= 2 && previous && latest && previous.id !== latest.id;

  const handleCompare = () => {
    if (!canCompare || !previous || !latest) return;
    const previousDate = previous.reportDate?.slice(0, 10);
    const latestDate = latest.reportDate?.slice(0, 10);
    if (!previousDate || !latestDate) {
      setSelectionError('Both selected reports need a report date to establish previous and latest order.');
      setHasCompared(false);
      return;
    }
    if (previousDate > latestDate) {
      setSelectionError('Choose a previous report dated before or on the latest report.');
      setHasCompared(false);
      return;
    }
    setSelectionError('');
    setHasCompared(true);
  };

  const changePrevious = (id: string) => { setPreviousId(id); setHasCompared(false); setSelectionError(''); };
  const changeLatest = (id: string) => { setLatestId(id); setHasCompared(false); setSelectionError(''); };

  if (reports.length < 2) {
    return <EmptyState title="Two verified reports are needed" description="At least two verified source documents are required before you can select a previous and latest report." />;
  }

  return (
    <div className="space-y-5">
      <Card className="space-y-4">
        <div>
          <div className="flex items-center gap-2">
            <GitCompareArrows className="h-5 w-5 text-teal-700" aria-hidden="true" />
            <h2 className="text-base font-semibold text-slate-900">Compare verified reports</h2>
          </div>
          <p className="mt-1 text-sm text-slate-600">Changes are shown descriptively. An increase or decrease is not a clinical judgment.</p>
        </div>
        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <label htmlFor="previous-report" className="mb-1.5 block text-xs font-semibold text-slate-700">Previous report</label>
            <select id="previous-report" value={previousId} onChange={(event) => changePrevious(event.target.value)} className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-600/20">
              {reports.map((report) => <option key={report.id} value={report.id}>{reportOptionLabel(report)}</option>)}
            </select>
          </div>
          <div>
            <label htmlFor="latest-report" className="mb-1.5 block text-xs font-semibold text-slate-700">Latest report</label>
            <select id="latest-report" value={latestId} onChange={(event) => changeLatest(event.target.value)} className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-600/20">
              {reports.map((report) => <option key={report.id} value={report.id}>{reportOptionLabel(report)}</option>)}
            </select>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <button type="button" disabled={!canCompare} onClick={handleCompare} className="inline-flex items-center gap-2 rounded-lg bg-teal-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-teal-800 focus:outline-none focus:ring-2 focus:ring-teal-600/30 disabled:cursor-not-allowed disabled:opacity-50">
            <GitCompareArrows className="h-4 w-4" aria-hidden="true" />Compare Reports
          </button>
          {selectionError ? <p role="alert" className="text-sm text-rose-700">{selectionError}</p> : null}
        </div>
      </Card>

      {hasCompared && previous && latest ? (
        <>
          <div className="grid gap-3 md:grid-cols-2">
            {[{ report: previous, label: 'Previous report' }, { report: latest, label: 'Latest report' }].map(({ report, label }) => (
              <Card key={report.id} className="space-y-2 bg-slate-50/60">
                <div className="flex items-center justify-between gap-2"><p className="text-xs font-semibold uppercase tracking-wide text-slate-600">{label}</p><StatusBadge status="verified" /></div>
                <p className="break-words text-sm font-semibold text-slate-900">{report.documentName}</p>
                <p className="text-xs text-slate-600">{report.documentType || 'Document type unavailable'} · {formatDate(report.reportDate)}</p>
              </Card>
            ))}
          </div>
          {comparisonRows.length === 0 ? (
            <EmptyState title="No test results to compare" description="The selected verified reports do not contain available test results." />
          ) : (
            <section aria-label="Report comparison results" className="space-y-3">
              <h2 className="text-sm font-semibold text-slate-800">Test result comparison ({comparisonRows.length})</h2>
              {comparisonRows.map((row) => <ComparisonResultRow key={row.key} row={row} />)}
            </section>
          )}
        </>
      ) : null}
    </div>
  );
}
