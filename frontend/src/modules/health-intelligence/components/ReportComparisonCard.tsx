import {
  ArrowDownRight,
  ArrowRight,
  ArrowUpRight,
  HelpCircle,
  Minus,
} from 'lucide-react';
import { Card, EmptyState, StatusBadge } from '../../../components';
import type {
  ChangeDirection,
  HealthRecord,
  ReportComparisonResult,
} from '../types/health.types';
import { formatRecordDate } from './recordDisplayUtils';

interface ReportComparisonCardProps {
  comparison: ReportComparisonResult | undefined;
  availableReports?: HealthRecord[];
  selectedPreviousId?: string;
  selectedLatestId?: string;
  onSelectPrevious?: (recordId: string) => void;
  onSelectLatest?: (recordId: string) => void;
}

const directionMeta: Record<
  ChangeDirection,
  {
    label: string;
    classes: string;
    icon: typeof Minus;
  }
> = {
  increased: {
    label: 'Increased',
    classes: 'border-sky-200 bg-sky-50 text-sky-800',
    icon: ArrowUpRight,
  },
  decreased: {
    label: 'Decreased',
    classes: 'border-indigo-200 bg-indigo-50 text-indigo-800',
    icon: ArrowDownRight,
  },
  unchanged: {
    label: 'Unchanged',
    classes: 'border-slate-200 bg-slate-100 text-slate-700',
    icon: Minus,
  },
  missing_data: {
    label: 'Missing in one report',
    classes: 'border-amber-200 bg-amber-50 text-amber-800',
    icon: HelpCircle,
  },
  not_comparable: {
    label: 'Units not comparable',
    classes: 'border-slate-200 bg-slate-100 text-slate-600',
    icon: HelpCircle,
  },
};

export function ReportComparisonCard({
  comparison,
  availableReports,
  selectedPreviousId,
  selectedLatestId,
  onSelectPrevious,
  onSelectLatest,
}: ReportComparisonCardProps) {
  const verifiedComparableReports = (availableReports ?? []).filter(
    (r) => r.verificationStatus === 'verified' && r.measurements.length > 0
  );

  const previous = comparison?.previousReport ?? null;
  const latest = comparison?.latestReport ?? null;
  const rows = comparison?.rows ?? [];

  return (
    <Card>
      <div className="mb-4 flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
        <div>
          <h2 className="text-base font-semibold text-slate-900">
            Previous vs. Latest Report Comparison
          </h2>
          <p className="text-xs text-slate-500">
            Side-by-side factual comparison of matching measurements with
            compatible units. Changes are shown neutrally without clinical
            judgement.
          </p>
        </div>

        {verifiedComparableReports.length >= 2 &&
        onSelectPrevious &&
        onSelectLatest ? (
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex items-center gap-1.5">
              <label
                htmlFor="compare-previous-select"
                className="text-xs font-medium text-slate-600"
              >
                Previous
              </label>
              <select
                id="compare-previous-select"
                value={selectedPreviousId || previous?.id || ''}
                onChange={(e) => onSelectPrevious(e.target.value)}
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800 focus:border-teal-500 focus:outline-none"
              >
                {verifiedComparableReports.map((report) => (
                  <option key={report.id} value={report.id}>
                    {formatRecordDate(report.recordDate)} · {report.title}
                  </option>
                ))}
              </select>
            </div>
            <ArrowRight className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
            <div className="flex items-center gap-1.5">
              <label
                htmlFor="compare-latest-select"
                className="text-xs font-medium text-slate-600"
              >
                Latest
              </label>
              <select
                id="compare-latest-select"
                value={selectedLatestId || latest?.id || ''}
                onChange={(e) => onSelectLatest(e.target.value)}
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800 focus:border-teal-500 focus:outline-none"
              >
                {verifiedComparableReports.map((report) => (
                  <option key={report.id} value={report.id}>
                    {formatRecordDate(report.recordDate)} · {report.title}
                  </option>
                ))}
              </select>
            </div>
          </div>
        ) : null}
      </div>

      {!previous || !latest ? (
        <EmptyState
          title="Not enough confirmed reports to compare"
          description="At least two confirmed reports with numerical measurements are needed to perform a side-by-side comparison."
        />
      ) : (
        <div className="space-y-4">
          {/* Side-by-side Report Headers */}
          <div className="grid gap-3 md:grid-cols-2">
            <div className="rounded-lg border border-slate-200 bg-slate-50/80 p-3.5">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-semibold tracking-wide text-slate-500 uppercase">
                  Previous Report
                </span>
                <StatusBadge
                  status={previous.verificationStatus}
                  isDemo={previous.isDemoData}
                />
              </div>
              <div className="mt-1.5 text-sm font-semibold text-slate-900">
                {previous.title}
              </div>
              <div className="mt-1 text-xs text-slate-600">
                Date: {formatRecordDate(previous.recordDate)}
              </div>
              <div className="mt-0.5 truncate text-xs text-slate-500">
                Source: {previous.sourceDocumentName}
              </div>
            </div>

            <div className="rounded-lg border border-teal-200 bg-teal-50/40 p-3.5">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-semibold tracking-wide text-teal-700 uppercase">
                  Latest Report
                </span>
                <StatusBadge
                  status={latest.verificationStatus}
                  isDemo={latest.isDemoData}
                />
              </div>
              <div className="mt-1.5 text-sm font-semibold text-slate-900">
                {latest.title}
              </div>
              <div className="mt-1 text-xs text-slate-600">
                Date: {formatRecordDate(latest.recordDate)}
              </div>
              <div className="mt-0.5 truncate text-xs text-slate-500">
                Source: {latest.sourceDocumentName}
              </div>
            </div>
          </div>

          {/* Measurement Comparison Table */}
          {rows.length === 0 ? (
            <EmptyState
              title="No measurements found in selected reports"
              description="The selected reports do not contain numerical measurements to compare."
            />
          ) : (
            <div className="overflow-x-auto rounded-lg border border-slate-200">
              <table className="min-w-full divide-y divide-slate-200 text-sm">
                <thead className="bg-slate-50 text-left text-xs font-semibold tracking-wide text-slate-600 uppercase">
                  <tr>
                    <th className="px-4 py-3">Measurement</th>
                    <th className="px-4 py-3">
                      Previous ({formatRecordDate(previous.recordDate)})
                    </th>
                    <th className="px-4 py-3">
                      Latest ({formatRecordDate(latest.recordDate)})
                    </th>
                    <th className="px-4 py-3">Unit</th>
                    <th className="px-4 py-3">Change</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 bg-white">
                  {rows.map((row) => {
                    const meta = directionMeta[row.changeDirection];
                    const DirectionIcon = meta.icon;
                    const deltaFormatted =
                      row.delta !== null
                        ? `${row.delta > 0 ? '+' : ''}${row.delta}`
                        : null;

                    return (
                      <tr key={row.metricKey} className="hover:bg-slate-50/70">
                        <td className="px-4 py-3 font-medium text-slate-900">
                          <div>{row.label}</div>
                          {row.incompatibilityReason ? (
                            <div className="text-xs font-normal text-slate-500">
                              {row.incompatibilityReason}
                            </div>
                          ) : null}
                        </td>
                        <td className="px-4 py-3 text-slate-700">
                          {row.previousValue !== null
                            ? `${row.previousValue}${row.previousUnit ? ` ${row.previousUnit}` : ''}`
                            : '— Not recorded'}
                        </td>
                        <td className="px-4 py-3 font-medium text-slate-900">
                          {row.latestValue !== null
                            ? `${row.latestValue}${row.latestUnit ? ` ${row.latestUnit}` : ''}`
                            : '— Not recorded'}
                        </td>
                        <td className="px-4 py-3 text-slate-600">
                          {row.unit ?? 'Mixed'}
                        </td>
                        <td className="px-4 py-3">
                          <span
                            className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium ${meta.classes}`}
                          >
                            <DirectionIcon className="h-3.5 w-3.5" aria-hidden="true" />
                            <span>
                              {meta.label}
                              {deltaFormatted && row.comparable && row.delta !== 0
                                ? ` (${deltaFormatted} ${row.unit ?? ''})`
                                : ''}
                            </span>
                          </span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </Card>
  );
}
