import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  AlertCircle,
  ArrowDownRight,
  ArrowUpRight,
  GitCompareArrows,
  Minus,
} from 'lucide-react';
import {
  AuthRequiredState,
  Card,
  EmptyState,
  ErrorState,
  LoadingState,
  StatusBadge,
} from '../../../components';
import {
  extractApiErrorMessage,
  fetchReportComparison,
  isUnauthenticatedError,
  type ComparisonKind,
  type ComparisonRow,
  type ComparisonValueSide,
  type TimelineReport,
} from '../services/healthIntelligenceService';
import { formatReportDate } from './recordDisplayUtils';

interface ReportComparisonFeatureProps {
  reports: TimelineReport[];
}

function reportOptionLabel(report: TimelineReport): string {
  return `${report.documentName} · ${report.documentType || 'Type unavailable'} · ${formatReportDate(report.reportDate)}`;
}

function formatSideValue(item: ComparisonValueSide | undefined): string {
  if (!item) return 'Not recorded';
  return `${item.value ?? 'Value unavailable'}${item.unit ? ` ${item.unit}` : ''}`;
}

function formatSideRange(item: ComparisonValueSide | undefined): string {
  if (!item) return 'Not recorded';
  const { reference_min: min, reference_max: max } = item;
  if (min == null && max == null) return 'Not provided';
  if (min == null) return `≤ ${max}`;
  if (max == null) return `≥ ${min}`;
  return `${min} – ${max}`;
}

function kindBadgeLabel(kind: ComparisonKind): string {
  switch (kind) {
    case 'matched':
      return 'Matched test';
    case 'unit_mismatch':
      return 'Incompatible units · not compared';
    case 'previous_only':
      return 'Unmatched · only in previous report';
    case 'latest_only':
      return 'Unmatched · only in latest report';
    case 'ambiguous':
      return 'Ambiguous · multiple results';
  }
}

function formatMatchedChange(row: ComparisonRow): {
  label: string;
  icon: typeof Minus;
} {
  if (row.difference === null) {
    return { label: 'Matched · numeric difference unavailable', icon: Minus };
  }
  if (row.difference === 0) {
    return { label: 'Unchanged (0)', icon: Minus };
  }
  const unit = row.latest[0]?.unit ?? row.previous[0]?.unit ?? '';
  const sign = row.difference > 0 ? '+' : '';
  const diffRounded = Number(row.difference.toPrecision(12));
  const pct =
    row.percentage_change !== null
      ? ` (${row.percentage_change > 0 ? '+' : ''}${row.percentage_change.toFixed(1)}%)`
      : '';

  return row.difference > 0
    ? {
        label: `Increased by ${sign}${diffRounded}${unit ? ` ${unit}` : ''}${pct}`,
        icon: ArrowUpRight,
      }
    : {
        label: `Decreased by ${diffRounded}${unit ? ` ${unit}` : ''}${pct}`,
        icon: ArrowDownRight,
      };
}

function ResultSide({
  label,
  side,
  reportDate,
}: {
  label: string;
  side: ComparisonValueSide | undefined;
  reportDate?: string;
}) {
  return (
    <div className="rounded-lg border border-[#E5E9E5] bg-[#F7F8F4] p-3">
      <p className="text-[11px] font-semibold tracking-wide text-[#78847E] uppercase">
        {label}
      </p>
      {side ? (
        <>
          {reportDate ? <p className="mt-1 text-xs text-[#78847E]">Report date: {formatReportDate(reportDate)}</p> : null}
          <p className="mt-1 text-sm font-semibold text-[#283A35]">
            {formatSideValue(side)}
          </p>
          <p className="mt-1 text-xs text-[#78847E]">
            Reference: {formatSideRange(side)}
          </p>
          <p className="mt-0.5 text-xs text-[#78847E]">
            Status: {side.status || 'Not provided'}
          </p>
        </>
      ) : (
        <p className="mt-1 text-sm text-[#78847E]">Not recorded</p>
      )}
    </div>
  );
}

function ComparisonRowCard({ row }: { row: ComparisonRow }) {
  const previous = row.previous.length === 1 ? row.previous[0] : undefined;
  const latest = row.latest.length === 1 ? row.latest[0] : undefined;
  const isMatched = row.kind === 'matched';
  const matchedMeta = isMatched ? formatMatchedChange(row) : null;
  const BadgeIcon = matchedMeta?.icon ?? AlertCircle;

  return (
    <article className="rounded-xl border border-[#E5E9E5] bg-[#FFFFFF] p-4 sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h3 className="text-sm font-semibold text-[#283A35]">
          {row.test_name}
        </h3>
        <span
          className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium ${
            isMatched
              ? 'border-[#D4E4DC] bg-[#E5EEE7] text-[#283A35]'
              : 'border-amber-200 bg-amber-50 text-amber-900'
          }`}
        >
          <BadgeIcon
            className={`h-3.5 w-3.5 ${isMatched ? 'text-[#3F806F]' : 'text-amber-700'}`}
            aria-hidden="true"
          />
          {matchedMeta ? matchedMeta.label : kindBadgeLabel(row.kind)}
        </span>
      </div>

      {row.kind === 'unit_mismatch' ? (
        <p className="mt-2 text-xs text-[#78847E]">
          Units differ between the selected reports ({previous?.unit || 'missing'} vs.{' '}
          {latest?.unit || 'missing'}), so no unit conversion or numeric difference was computed.
        </p>
      ) : null}

      {row.kind === 'ambiguous' ? (
        <p className="mt-2 text-xs text-[#78847E]">
          This test appears more than once in at least one report, so entries were
          left unmatched to avoid an unreliable comparison.
        </p>
      ) : null}

      {row.explanation ? (
        <p className="mt-3 rounded-lg bg-[#F7F8F4] p-3 text-sm text-[#283A35]">{row.explanation}</p>
      ) : null}
      {row.warnings.length > 0 ? (
        <ul className="mt-2 list-disc pl-5 text-xs text-amber-800">
          {row.warnings.map((warning, index) => <li key={index}>{warning}</li>)}
        </ul>
      ) : null}
      <p className="mt-2 break-all text-[11px] text-[#78847E]">
        Source documents: {row.previous_document_id} · {row.latest_document_id}
      </p>

      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        <ResultSide label="Previous report" side={previous} reportDate={row.previous_report_date} />
        <ResultSide label="Latest report" side={latest} reportDate={row.latest_report_date} />
      </div>

      {row.kind === 'ambiguous' ? (
        <div className="mt-3 grid gap-3 text-xs text-[#78847E] sm:grid-cols-2">
          <div>
            <p className="mb-1 font-medium text-[#283A35]">Previous results</p>
            {row.previous.map((item, idx) => (
              <p key={`prev-${idx}`}>
                {formatSideValue(item)} · {item.status || 'Status unavailable'}
              </p>
            ))}
          </div>
          <div>
            <p className="mb-1 font-medium text-[#283A35]">Latest results</p>
            {row.latest.map((item, idx) => (
              <p key={`lat-${idx}`}>
                {formatSideValue(item)} · {item.status || 'Status unavailable'}
              </p>
            ))}
          </div>
        </div>
      ) : null}
    </article>
  );
}

export function ReportComparisonFeature({
  reports,
}: ReportComparisonFeatureProps) {
  const datedReports = useMemo(
    () => reports.filter((report) => Boolean(report.reportDate)),
    [reports]
  );
  const undatedReportCount = reports.length - datedReports.length;

  const [latestId, setLatestId] = useState(datedReports[0]?.id ?? '');
  const [previousId, setPreviousId] = useState(datedReports[1]?.id ?? '');
  const [selectionError, setSelectionError] = useState('');
  const [submittedPair, setSubmittedPair] = useState<{
    previousId: string;
    latestId: string;
  } | null>(null);

  const latest = datedReports.find((report) => report.id === latestId) ?? null;
  const previous =
    datedReports.find((report) => report.id === previousId) ?? null;

  const comparisonQuery = useQuery({
    queryKey: [
      'health-intelligence',
      'report-comparison',
      submittedPair?.previousId ?? '',
      submittedPair?.latestId ?? '',
    ],
    queryFn: () =>
      fetchReportComparison(
        submittedPair!.previousId,
        submittedPair!.latestId
      ),
    enabled: Boolean(submittedPair),
  });

  const canCompare =
    datedReports.length >= 2 &&
    Boolean(previous) &&
    Boolean(latest) &&
    previous?.id !== latest?.id;

  const handleCompare = () => {
    if (!canCompare || !previous || !latest) return;
    const prevDate = previous.reportDate?.slice(0, 10) ?? '';
    const latDate = latest.reportDate?.slice(0, 10) ?? '';
    if (!prevDate || !latDate) {
      setSelectionError(
        'Both selected reports need a report date to compare chronologically.'
      );
      return;
    }
    if (prevDate > latDate) {
      setSelectionError(
        'The previous report date must be on or before the latest report date.'
      );
      return;
    }
    setSelectionError('');
    setSubmittedPair({ previousId: previous.id, latestId: latest.id });
  };

  if (datedReports.length < 2) {
    return (
      <EmptyState
        title="Two dated verified reports are needed"
        description={
          undatedReportCount > 0
            ? `${undatedReportCount} verified report${undatedReportCount === 1 ? " has" : "s have"} no report date. In Health Timeline, enter the date printed on each report; once two reports are dated, select Compare again.`
            : "At least two verified laboratory reports with report dates are required before you can compare a previous and latest report."
        }
      />
    );
  }

  return (
    <div className="space-y-5">
      <Card className="space-y-4">
        <div>
          <div className="flex items-center gap-2">
            <GitCompareArrows
              className="h-5 w-5 text-[#3F806F]"
              aria-hidden="true"
            />
            <h2 className="text-base font-semibold text-[#283A35]">
              Compare verified reports
            </h2>
          </div>
          <p className="mt-1 text-sm text-[#78847E]">
            Differences are computed on the backend from verified records only and
            describe numeric changes without clinical interpretation.
          </p>
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <label
              htmlFor="previous-report-select"
              className="mb-1.5 block text-xs font-semibold text-[#283A35]"
            >
              Previous report
            </label>
            <select
              id="previous-report-select"
              value={previousId}
              onChange={(event) => {
                setPreviousId(event.target.value);
                setSelectionError('');
              }}
              className="w-full rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] px-3 py-2.5 text-sm text-[#283A35] focus:border-[#3F806F] focus:outline-none focus:ring-2 focus:ring-[#3F806F]/20"
            >
              {datedReports.map((report) => (
                <option key={report.id} value={report.id}>
                  {reportOptionLabel(report)}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="latest-report-select"
              className="mb-1.5 block text-xs font-semibold text-[#283A35]"
            >
              Latest report
            </label>
            <select
              id="latest-report-select"
              value={latestId}
              onChange={(event) => {
                setLatestId(event.target.value);
                setSelectionError('');
              }}
              className="w-full rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] px-3 py-2.5 text-sm text-[#283A35] focus:border-[#3F806F] focus:outline-none focus:ring-2 focus:ring-[#3F806F]/20"
            >
              {datedReports.map((report) => (
                <option key={report.id} value={report.id}>
                  {reportOptionLabel(report)}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            disabled={!canCompare || comparisonQuery.isFetching}
            onClick={handleCompare}
            className="inline-flex items-center gap-2 rounded-lg bg-[#3F806F] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#356c5e] focus:outline-none focus:ring-2 focus:ring-[#3F806F]/30 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <GitCompareArrows className="h-4 w-4" aria-hidden="true" />
            Compare Reports
          </button>
          {previous?.id === latest?.id ? (
            <p className="text-xs text-[#78847E]">
              Choose two distinct reports to compare.
            </p>
          ) : null}
          {selectionError ? (
            <p role="alert" className="text-sm text-rose-700">
              {selectionError}
            </p>
          ) : null}
        </div>
      </Card>

      {comparisonQuery.isLoading ? (
        <LoadingState label="Comparing selected reports..." />
      ) : comparisonQuery.isError ? (
        isUnauthenticatedError(comparisonQuery.error) ? (
          <AuthRequiredState
            featureName="report comparisons"
            onRetry={() => comparisonQuery.refetch()}
          />
        ) : (
          <ErrorState
            title="Unable to compare reports"
            message={extractApiErrorMessage(
              comparisonQuery.error,
              'Could not load comparison for the selected reports.'
            )}
            onRetry={() => comparisonQuery.refetch()}
          />
        )
      ) : comparisonQuery.data ? (
        <>
          <div className="grid gap-3 md:grid-cols-2">
            {[
              {
                doc: comparisonQuery.data.previous_document,
                label: 'Previous report',
              },
              {
                doc: comparisonQuery.data.latest_document,
                label: 'Latest report',
              },
            ].map(({ doc, label }) => (
              <Card key={doc.id} className="space-y-2 bg-[#F7F8F4]/70">
                <div className="flex items-center justify-between gap-2">
                  <p className="text-xs font-semibold tracking-wide text-[#78847E] uppercase">
                    {label}
                  </p>
                  <StatusBadge status="verified" />
                </div>
                <p className="break-words text-sm font-semibold text-[#283A35]">
                  {doc.file_name || 'Unnamed document'}
                </p>
                <p className="text-xs text-[#78847E]">
                  {doc.document_type || 'Document type unavailable'} ·{' '}
                  {formatReportDate(doc.report_date)}
                </p>
              </Card>
            ))}
          </div>

          {comparisonQuery.data.comparisons.length === 0 ? (
            <EmptyState
              title="No verified test results to compare"
              description="Neither selected report contains verified test measurements."
            />
          ) : (
            <section
              aria-label="Report comparison results"
              className="space-y-3"
            >
              <h3 className="text-sm font-semibold text-[#283A35]">
                Comparison rows ({comparisonQuery.data.count})
              </h3>
              {comparisonQuery.data.comparisons.map((row, idx) => (
                <ComparisonRowCard key={`${row.test_name}-${idx}`} row={row} />
              ))}
            </section>
          )}
        </>
      ) : null}
    </div>
  );
}
