import { useEffect, useMemo, useState } from 'react';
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
  type ComparisonRow,
  type TimelineReport,
} from '../services/healthIntelligenceService';
import {
  formatComparisonCell,
  formatComparisonDifference,
  formatRowReferenceRange,
  getValueChangeDisplay,
  isComparableLabReport,
  orderReportsChronologically,
  type ValueChangeTone,
} from '../services/reportComparison';
import { formatReportDate } from './recordDisplayUtils';

interface ReportComparisonFeatureProps {
  reports: TimelineReport[];
}

function reportOptionLabel(report: TimelineReport): string {
  const originalPart =
    report.originalFileName && report.originalFileName !== report.documentName
      ? ` (${report.originalFileName})`
      : '';
  return `${report.documentName}${originalPart} · ${report.documentType || 'Lab report'} · ${formatReportDate(report.reportDate)}`;
}

const VALUE_CHANGE_STYLES: Record<
  ValueChangeTone,
  { badge: string; iconClass: string }
> = {
  increased: {
    badge: 'border-sky-200 bg-sky-50 text-sky-900',
    iconClass: 'text-sky-700',
  },
  decreased: {
    badge: 'border-indigo-200 bg-indigo-50 text-indigo-900',
    iconClass: 'text-indigo-700',
  },
  unchanged: {
    badge: 'border-[#D4E4DC] bg-[#F7F8F4] text-[#52645C]',
    iconClass: 'text-[#52645C]',
  },
  warning: {
    badge: 'border-amber-200 bg-amber-50 text-amber-900',
    iconClass: 'text-amber-700',
  },
  muted: {
    badge: 'border-[#E5E9E5] bg-[#F7F8F4] text-[#78847E]',
    iconClass: 'text-[#78847E]',
  },
};

function ValueChangeBadge({ row }: { row: ComparisonRow }) {
  const display = getValueChangeDisplay(row);
  const style = VALUE_CHANGE_STYLES[display.tone];
  const Icon =
    display.tone === 'increased'
      ? ArrowUpRight
      : display.tone === 'decreased'
        ? ArrowDownRight
        : display.tone === 'warning'
          ? AlertCircle
          : Minus;

  return (
    <span
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border px-2.5 py-1 text-xs font-medium ${style.badge}`}
    >
      <Icon className={`h-3.5 w-3.5 shrink-0 ${style.iconClass}`} aria-hidden="true" />
      <span>{display.label}</span>
    </span>
  );
}

function ComparisonTableRow({ row }: { row: ComparisonRow }) {
  const report1Cell = formatComparisonCell(
    row.previous,
    row.kind === 'latest_only'
  );
  const report2Cell = formatComparisonCell(
    row.latest,
    row.kind === 'previous_only'
  );
  const differenceDisplay = formatComparisonDifference(row);
  const referenceRange = formatRowReferenceRange(row);

  return (
    <tr className="transition-colors hover:bg-[#F7F8F4]/60">
      <td className="px-4 py-3.5 align-top">
        <div className="font-semibold text-[#283A35]">{row.test_name}</div>
        {referenceRange ? (
          <div className="mt-0.5 text-xs text-[#78847E]">{referenceRange}</div>
        ) : null}
        {row.warnings.length > 0 ? (
          <div className="mt-1 space-y-0.5 text-xs text-amber-800">
            {row.warnings.map((warning, idx) => (
              <p key={idx}>{warning}</p>
            ))}
          </div>
        ) : null}
      </td>

      <td className="px-4 py-3.5 align-top whitespace-nowrap">
        <span
          className={
            report1Cell.isMissing
              ? 'text-sm text-[#78847E]'
              : 'font-medium text-[#283A35]'
          }
        >
          {report1Cell.primary}
        </span>
        {report1Cell.isDuplicate ? (
          <div className="mt-0.5 text-xs text-amber-800">
            Duplicate entries — review required
          </div>
        ) : null}
        {report1Cell.status ? (
          <div className="mt-0.5 text-xs text-[#78847E]">
            Status: {report1Cell.status}
          </div>
        ) : null}
      </td>

      <td className="px-4 py-3.5 align-top whitespace-nowrap">
        <span
          className={
            report2Cell.isMissing
              ? 'text-sm text-[#78847E]'
              : 'font-medium text-[#283A35]'
          }
        >
          {report2Cell.primary}
        </span>
        {report2Cell.isDuplicate ? (
          <div className="mt-0.5 text-xs text-amber-800">
            Duplicate entries — review required
          </div>
        ) : null}
        {report2Cell.status ? (
          <div className="mt-0.5 text-xs text-[#78847E]">
            Status: {report2Cell.status}
          </div>
        ) : null}
      </td>

      <td className="px-4 py-3.5 align-top whitespace-nowrap">
        <div
          className={
            row.kind === 'matched' && row.difference !== null
              ? 'font-semibold text-[#283A35]'
              : 'text-sm text-[#78847E]'
          }
        >
          {differenceDisplay.primary}
        </div>
        {differenceDisplay.percentage ? (
          <div className="mt-0.5 text-xs text-[#78847E]">
            ({differenceDisplay.percentage})
          </div>
        ) : null}
        {differenceDisplay.note ? (
          <div className="mt-0.5 text-xs text-[#78847E]">
            {differenceDisplay.note}
          </div>
        ) : null}
      </td>

      <td className="px-4 py-3.5 align-top">
        <ValueChangeBadge row={row} />
      </td>
    </tr>
  );
}

export function ReportComparisonFeature({
  reports,
}: ReportComparisonFeatureProps) {
  const comparableLabReports = useMemo(
    () => reports.filter(isComparableLabReport),
    [reports]
  );
  const undatedLabCount = useMemo(
    () =>
      reports.filter(
        (report) =>
          !report.reportDate &&
          (!report.documentType ||
            ['lab', 'lab_report'].includes(report.documentType.trim().toLowerCase()))
      ).length,
    [reports]
  );

  const [firstReportId, setFirstReportId] = useState(
    comparableLabReports[1]?.id ?? ''
  );
  const [secondReportId, setSecondReportId] = useState(
    comparableLabReports[0]?.id ?? ''
  );
  const [selectionError, setSelectionError] = useState('');
  const [submittedPair, setSubmittedPair] = useState<{
    previousId: string;
    latestId: string;
  } | null>(null);

  useEffect(() => {
    if (comparableLabReports.length < 2) return;
    const validIds = new Set(comparableLabReports.map((r) => r.id));
    if (!validIds.has(firstReportId) || !validIds.has(secondReportId)) {
      setFirstReportId(comparableLabReports[1]?.id ?? '');
      setSecondReportId(comparableLabReports[0]?.id ?? '');
    }
  }, [comparableLabReports, firstReportId, secondReportId]);

  const firstReport =
    comparableLabReports.find((report) => report.id === firstReportId) ?? null;
  const secondReport =
    comparableLabReports.find((report) => report.id === secondReportId) ?? null;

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
    comparableLabReports.length >= 2 &&
    Boolean(firstReport) &&
    Boolean(secondReport) &&
    firstReport?.id !== secondReport?.id;

  const handleCompare = () => {
    if (!firstReport || !secondReport) {
      setSelectionError('Select two confirmed laboratory reports to compare.');
      return;
    }
    if (firstReport.id === secondReport.id) {
      setSelectionError('Choose two distinct reports to compare.');
      return;
    }
    if (!firstReport.reportDate || !secondReport.reportDate) {
      setSelectionError(
        'Both selected reports need a report date to compare chronologically.'
      );
      return;
    }
    const { older, newer } = orderReportsChronologically(
      firstReport,
      secondReport
    );
    setSelectionError('');
    setSubmittedPair({ previousId: older.id, latestId: newer.id });
  };

  if (comparableLabReports.length < 2) {
    return (
      <EmptyState
        title="Two confirmed dated reports are needed"
        description={
          undatedLabCount > 0
            ? `${undatedLabCount} verified laboratory report${undatedLabCount === 1 ? ' has' : 's have'} no report date. In Health Timeline, enter the date printed on each report; once at least two confirmed reports are dated, return here to compare.`
            : 'At least two confirmed laboratory reports with report dates are required before you can compare results.'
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
              Compare verified laboratory reports
            </h2>
          </div>
          <p className="mt-1 text-sm text-[#78847E]">
            Select any two confirmed reports. The older report is placed in Report 1
            and the newer report in Report 2. Differences are computed from verified
            records without clinical interpretation.
          </p>
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <label
              htmlFor="previous-report-select"
              className="mb-1.5 block text-xs font-semibold text-[#283A35]"
            >
              First report
            </label>
            <select
              id="previous-report-select"
              value={firstReportId}
              onChange={(event) => {
                setFirstReportId(event.target.value);
                setSelectionError('');
              }}
              className="w-full rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] px-3 py-2.5 text-sm text-[#283A35] focus:border-[#3F806F] focus:outline-none focus:ring-2 focus:ring-[#3F806F]/20"
            >
              {comparableLabReports.map((report) => (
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
              Second report
            </label>
            <select
              id="latest-report-select"
              value={secondReportId}
              onChange={(event) => {
                setSecondReportId(event.target.value);
                setSelectionError('');
              }}
              className="w-full rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] px-3 py-2.5 text-sm text-[#283A35] focus:border-[#3F806F] focus:outline-none focus:ring-2 focus:ring-[#3F806F]/20"
            >
              {comparableLabReports.map((report) => (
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
          {firstReport?.id === secondReport?.id ? (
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
                label: `Report 1 (${formatReportDate(comparisonQuery.data.previous_document.report_date)})`,
              },
              {
                doc: comparisonQuery.data.latest_document,
                label: `Report 2 (${formatReportDate(comparisonQuery.data.latest_document.report_date)})`,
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
                  {doc.display_name || doc.file_name || 'Unnamed document'}
                </p>
                {doc.file_name ? (
                  <p className="break-all text-xs text-[#52645C]">
                    Original file: {doc.file_name}
                  </p>
                ) : null}
                <p className="text-xs text-[#78847E]">
                  {doc.document_type || 'Lab report'} ·{' '}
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
            <section aria-label="Report comparison table" className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-semibold text-[#283A35]">
                  Comparison table ({comparisonQuery.data.count})
                </h3>
                <p className="text-xs text-[#78847E]">
                  Difference = Report 2 − Report 1
                </p>
              </div>
              <Card padding="none" className="overflow-hidden">
                <div className="overflow-x-auto">
                  <table className="min-w-full divide-y divide-[#E5E9E5] text-left text-sm">
                    <thead className="bg-[#F7F8F4]">
                      <tr>
                        <th
                          scope="col"
                          className="px-4 py-3 text-xs font-semibold tracking-wide text-[#52645C] uppercase"
                        >
                          Component
                        </th>
                        <th
                          scope="col"
                          className="px-4 py-3 text-xs font-semibold tracking-wide text-[#52645C] uppercase whitespace-nowrap"
                        >
                          Report 1 (
                          {formatReportDate(
                            comparisonQuery.data.previous_document.report_date
                          )}
                          )
                        </th>
                        <th
                          scope="col"
                          className="px-4 py-3 text-xs font-semibold tracking-wide text-[#52645C] uppercase whitespace-nowrap"
                        >
                          Report 2 (
                          {formatReportDate(
                            comparisonQuery.data.latest_document.report_date
                          )}
                          )
                        </th>
                        <th
                          scope="col"
                          className="px-4 py-3 text-xs font-semibold tracking-wide text-[#52645C] uppercase whitespace-nowrap"
                        >
                          Difference in reports
                        </th>
                        <th
                          scope="col"
                          className="px-4 py-3 text-xs font-semibold tracking-wide text-[#52645C] uppercase whitespace-nowrap"
                        >
                          Value change
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#E5E9E5] bg-[#FFFFFF]">
                      {comparisonQuery.data.comparisons.map((row, idx) => (
                        <ComparisonTableRow
                          key={`${row.test_name}-${idx}`}
                          row={row}
                        />
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
            </section>
          )}
        </>
      ) : null}
    </div>
  );
}
