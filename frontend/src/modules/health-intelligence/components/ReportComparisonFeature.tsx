import { Fragment, useEffect, useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  Activity,
  AlertCircle,
  ArrowDownRight,
  ArrowUpRight,
  CalendarRange,
  Check,
  ChevronDown,
  GitCompareArrows,
  Info,
  Minus,
  RotateCcw,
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
  formatProfileDemographics,
  formatRelationshipLabel,
  useActiveProfile,
} from '../context/ActiveProfileContext';
import { HEALTH_INTELLIGENCE_QUERY_KEY } from '../services/documentWorkflow';
import {
  extractApiErrorMessage,
  fetchEligibleComparisonReports,
  fetchMultiReportComparison,
  isUnauthenticatedError,
  type EligibleComparisonReport,
  type MultiComparisonParameterRow,
  type TimelineReport,
} from '../services/healthIntelligenceService';
import {
  buildMultiSummaryHighlights,
  formatCellReferenceInterval,
  formatMonthLabel,
  formatMultiSignedDelta,
  getReferenceStatusDisplay,
  getTrendDisplay,
  validateMonthRange,
  validateMultiReportSelection,
  type ValueChangeTone,
} from '../services/reportComparison';
import { formatReportDate } from './recordDisplayUtils';

interface ReportComparisonFeatureProps {
  reports?: TimelineReport[];
}

function formatDocumentTypeLabel(docType: string): string {
  const normalized = docType.trim().toLowerCase();
  if (normalized === 'lab_report' || normalized === 'lab') {
    return 'Lab report';
  }
  if (normalized === 'prescription') return 'Prescription';
  return docType || 'Lab report';
}

const TREND_BADGE_STYLES: Record<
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

function TrendBadge({ row }: { row: MultiComparisonParameterRow }) {
  const display = getTrendDisplay(row.trend);
  const style = TREND_BADGE_STYLES[display.tone];
  const Icon =
    row.trend === 'increasing'
      ? ArrowUpRight
      : row.trend === 'decreasing'
        ? ArrowDownRight
        : row.trend === 'fluctuating'
          ? Activity
          : row.trend === 'insufficient_data'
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

const EMPTY_ELIGIBLE_REPORTS: EligibleComparisonReport[] = [];

export function ReportComparisonFeature({
  reports: initialTimelineReports,
}: ReportComparisonFeatureProps) {
  const {
    profiles,
    activeProfileId,
    activeProfile,
    setActiveProfileId,
  } = useActiveProfile();

  const [fromMonth, setFromMonth] = useState('');
  const [toMonth, setToMonth] = useState('');
  const [selectedDocumentType, setSelectedDocumentType] = useState('all');
  const [tolerancePercent, setTolerancePercent] = useState<number>(0);

  const [selectedReportIds, setSelectedReportIds] = useState<string[]>([]);
  const [selectionError, setSelectionError] = useState('');
  const [submittedRequest, setSubmittedRequest] = useState<{
    profileId: string;
    documentIds: string[];
    tolerancePercent: number;
  } | null>(null);
  const [expandedAnalytes, setExpandedAnalytes] = useState<Record<string, boolean>>({});

  const effectiveProfileId = activeProfileId || profiles[0]?.id || '';
  const monthRangeError = useMemo(
    () => validateMonthRange(fromMonth, toMonth),
    [fromMonth, toMonth]
  );

  // Clear active comparison whenever active profile changes so two profiles are never mixed.
  useEffect(() => {
    setSelectedReportIds([]);
    setSubmittedRequest(null);
    setSelectionError('');
    setExpandedAnalytes({});
  }, [effectiveProfileId]);

  const allReportsMetaQuery = useQuery({
    queryKey: [
      ...HEALTH_INTELLIGENCE_QUERY_KEY,
      'comparison-reports',
      'all-meta',
      effectiveProfileId || 'all',
    ],
    queryFn: () =>
      fetchEligibleComparisonReports({
        profile_id: effectiveProfileId || undefined,
      }),
    enabled: Boolean(effectiveProfileId),
  });

  const eligibleReportsQuery = useQuery({
    queryKey: [
      ...HEALTH_INTELLIGENCE_QUERY_KEY,
      'comparison-reports',
      fromMonth || 'any',
      toMonth || 'any',
      effectiveProfileId || 'all',
      selectedDocumentType,
    ],
    queryFn: () =>
      fetchEligibleComparisonReports({
        from_month: fromMonth || undefined,
        to_month: toMonth || undefined,
        profile_id: effectiveProfileId || undefined,
        document_type:
          selectedDocumentType !== 'all' ? selectedDocumentType : undefined,
      }),
    enabled: !monthRangeError && Boolean(effectiveProfileId),
  });

  const availableTypeFilters = useMemo(() => {
    const types = new Set<string>();
    const metaReports = allReportsMetaQuery.data?.reports ?? [];
    for (const item of metaReports) {
      if (item.document_type?.trim()) types.add(item.document_type.trim());
      if (item.report_category?.trim()) types.add(item.report_category.trim());
    }
    if (types.size === 0 && initialTimelineReports) {
      for (const item of initialTimelineReports) {
        const dt = item.documentType?.trim().toLowerCase();
        if (dt && ['lab', 'lab_report'].includes(dt) && item.documentType) {
          types.add(item.documentType.trim());
        }
      }
    }
    return [...types].sort((a, b) => a.localeCompare(b));
  }, [allReportsMetaQuery.data, initialTimelineReports]);

  const eligibleReports =
    eligibleReportsQuery.data?.reports ?? EMPTY_ELIGIBLE_REPORTS;
  const excludedMissingDateCount =
    eligibleReportsQuery.data?.excluded_missing_date_count ?? 0;

  // Keep selected reports valid and auto-select chronological eligible reports (up to 5) by default.
  useEffect(() => {
    if (eligibleReports.length === 0) {
      setSelectedReportIds([]);
      setSubmittedRequest(null);
      return;
    }
    const eligibleSet = new Set(eligibleReports.map((r) => r.id));
    setSelectedReportIds((prev) => {
      const kept = prev.filter((id) => eligibleSet.has(id));
      if (kept.length >= 2) return kept;
      if (eligibleReports.length >= 2) {
        return eligibleReports.slice(0, 5).map((r) => r.id);
      }
      return eligibleReports.map((r) => r.id);
    });
  }, [eligibleReports]);

  const selectedReports = useMemo(() => {
    const byId = new Map(eligibleReports.map((r) => [r.id, r]));
    return selectedReportIds
      .map((id) => byId.get(id))
      .filter((r): r is EligibleComparisonReport => Boolean(r))
      .sort(
        (a, b) =>
          a.report_date.localeCompare(b.report_date) ||
          a.display_name.localeCompare(b.display_name)
      );
  }, [eligibleReports, selectedReportIds]);

  const multiSelectionError = useMemo(() => {
    if (eligibleReports.length < 2) return null;
    return validateMultiReportSelection(selectedReports);
  }, [eligibleReports.length, selectedReports]);

  const comparisonQuery = useQuery({
    queryKey: [
      'health-intelligence',
      'multi-report-comparison',
      submittedRequest?.profileId ?? '',
      submittedRequest?.documentIds.join(',') ?? '',
      submittedRequest?.tolerancePercent ?? 0,
    ],
    queryFn: () =>
      fetchMultiReportComparison({
        profileId: submittedRequest!.profileId || undefined,
        documentIds: submittedRequest!.documentIds,
        tolerancePercent: submittedRequest!.tolerancePercent,
      }),
    enabled: Boolean(submittedRequest),
  });

  const canCompare =
    Boolean(effectiveProfileId) &&
    !monthRangeError &&
    eligibleReports.length >= 2 &&
    selectedReports.length >= 2 &&
    !multiSelectionError;

  const hasActiveRangeFilters = Boolean(
    fromMonth || toMonth || selectedDocumentType !== 'all' || tolerancePercent > 0
  );

  const clearRangeFilters = () => {
    setFromMonth('');
    setToMonth('');
    setSelectedDocumentType('all');
    setTolerancePercent(0);
    setSelectionError('');
    setSubmittedRequest(null);
  };

  const toggleReportSelection = (reportId: string) => {
    setSelectionError('');
    setSubmittedRequest(null);
    setSelectedReportIds((prev) =>
      prev.includes(reportId)
        ? prev.filter((id) => id !== reportId)
        : [...prev, reportId]
    );
  };

  const handleCompare = () => {
    if (monthRangeError) {
      setSelectionError(monthRangeError);
      return;
    }
    const validationErr = validateMultiReportSelection(selectedReports);
    if (validationErr) {
      setSelectionError(validationErr);
      return;
    }
    setSelectionError('');
    setExpandedAnalytes({});
    setSubmittedRequest({
      profileId: effectiveProfileId,
      documentIds: selectedReports.map((r) => r.id),
      tolerancePercent,
    });
  };

  const activePeriodLabel =
    fromMonth && toMonth
      ? `${formatMonthLabel(fromMonth)} – ${formatMonthLabel(toMonth)}`
      : fromMonth
        ? `From ${formatMonthLabel(fromMonth)}`
        : toMonth
          ? `Through ${formatMonthLabel(toMonth)}`
          : 'All confirmed report dates';

  const comparisonData = comparisonQuery.data;
  const summaryHighlights = useMemo(
    () =>
      comparisonData
        ? buildMultiSummaryHighlights(comparisonData.parameters, 5)
        : [],
    [comparisonData]
  );

  return (
    <div className="space-y-5">
      {/* Date-Range, Profile & Document Type Filter Panel */}
      <Card className="space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <CalendarRange
                className="h-5 w-5 text-[#3F806F]"
                aria-hidden="true"
              />
              <h2 className="text-base font-semibold text-[#283A35]">
                Longitudinal multi-report filters
              </h2>
            </div>
            <p className="mt-1 text-sm text-[#78847E]">
              Filter confirmed laboratory reports for one family member by actual{' '}
              <span className="font-medium text-[#283A35]">report date</span>{' '}
              to compare 2, 3, 4, 5, or more reports parameter by parameter.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-full border border-[#D4E4DC] bg-[#E5EEE7] px-3 py-1 text-xs font-medium text-[#283A35]">
              {activePeriodLabel}
            </span>
            {hasActiveRangeFilters ? (
              <button
                type="button"
                onClick={clearRangeFilters}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#E5E9E5] bg-white px-3 py-1.5 text-xs font-medium text-[#3F806F] hover:bg-[#F7F8F4]"
              >
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                Clear filters
              </button>
            ) : null}
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          <div>
            <label
              htmlFor="comparison-profile-filter"
              className="mb-1.5 block text-xs font-semibold text-[#283A35]"
            >
              Active Health Profile
            </label>
            <select
              id="comparison-profile-filter"
              value={effectiveProfileId}
              onChange={(event) => {
                setActiveProfileId(event.target.value);
                setSelectionError('');
                setSubmittedRequest(null);
              }}
              className="w-full rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] px-3 py-2 text-sm text-[#283A35] focus:border-[#3F806F] focus:outline-none focus:ring-2 focus:ring-[#3F806F]/20"
            >
              {profiles.length === 0 ? (
                <option value="">No health profiles</option>
              ) : (
                profiles.map((profile) => (
                  <option key={profile.id} value={profile.id}>
                    {profile.full_name} ({formatRelationshipLabel(profile.relationship)})
                  </option>
                ))
              )}
            </select>
          </div>

          <div>
            <label
              htmlFor="comparison-from-month"
              className="mb-1.5 block text-xs font-semibold text-[#283A35]"
            >
              From Month
            </label>
            <input
              id="comparison-from-month"
              type="month"
              value={fromMonth}
              onChange={(event) => {
                setFromMonth(event.target.value);
                setSelectionError('');
                setSubmittedRequest(null);
              }}
              className="w-full rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] px-3 py-2 text-sm text-[#283A35] focus:border-[#3F806F] focus:outline-none focus:ring-2 focus:ring-[#3F806F]/20"
            />
          </div>

          <div>
            <label
              htmlFor="comparison-to-month"
              className="mb-1.5 block text-xs font-semibold text-[#283A35]"
            >
              To Month
            </label>
            <input
              id="comparison-to-month"
              type="month"
              value={toMonth}
              onChange={(event) => {
                setToMonth(event.target.value);
                setSelectionError('');
                setSubmittedRequest(null);
              }}
              className="w-full rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] px-3 py-2 text-sm text-[#283A35] focus:border-[#3F806F] focus:outline-none focus:ring-2 focus:ring-[#3F806F]/20"
            />
          </div>

          <div>
            <label
              htmlFor="comparison-document-type"
              className="mb-1.5 block text-xs font-semibold text-[#283A35]"
            >
              Document Type
            </label>
            <select
              id="comparison-document-type"
              value={selectedDocumentType}
              onChange={(event) => {
                setSelectedDocumentType(event.target.value);
                setSelectionError('');
                setSubmittedRequest(null);
              }}
              className="w-full rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] px-3 py-2 text-sm text-[#283A35] focus:border-[#3F806F] focus:outline-none focus:ring-2 focus:ring-[#3F806F]/20"
            >
              <option value="all">All laboratory reports</option>
              {availableTypeFilters.map((typeOption) => (
                <option key={typeOption} value={typeOption}>
                  {formatDocumentTypeLabel(typeOption)}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="comparison-stability-tolerance"
              className="mb-1.5 block text-xs font-semibold text-[#283A35]"
            >
              Stability tolerance
            </label>
            <select
              id="comparison-stability-tolerance"
              value={String(tolerancePercent)}
              onChange={(event) => {
                setTolerancePercent(Number(event.target.value));
                setSubmittedRequest(null);
              }}
              className="w-full rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] px-3 py-2 text-sm text-[#283A35] focus:border-[#3F806F] focus:outline-none focus:ring-2 focus:ring-[#3F806F]/20"
            >
              <option value="0">0% (Exact change)</option>
              <option value="1">±1% stable band</option>
              <option value="2">±2% stable band</option>
              <option value="5">±5% stable band</option>
            </select>
          </div>
        </div>

        {activeProfile ? (
          <p className="text-xs text-[#52645C]">
            Demographics for fallback reference intervals:{' '}
            <span className="font-medium text-[#283A35]">
              {activeProfile.full_name} — {formatProfileDemographics(activeProfile)}
            </span>
            {!activeProfile.date_of_birth || !activeProfile.sex_category ? (
              <span className="ml-1 text-amber-800">
                (Report-printed ranges always take priority; missing DOB or sex
                category limits age/sex-matched fallback ranges.)
              </span>
            ) : null}
          </p>
        ) : null}

        {monthRangeError ? (
          <div
            role="alert"
            className="flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-sm text-rose-800"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{monthRangeError}</span>
          </div>
        ) : null}

        {!monthRangeError && excludedMissingDateCount > 0 ? (
          <div className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50/70 px-3.5 py-2.5 text-xs text-amber-900">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" aria-hidden="true" />
            <span>
              {excludedMissingDateCount} confirmed laboratory report
              {excludedMissingDateCount === 1 ? ' is' : 's are'} excluded from
              date-range matching because{' '}
              {excludedMissingDateCount === 1 ? 'it has' : 'they have'} no
              printed report date. Add the actual report date in Health Timeline
              to make {excludedMissingDateCount === 1 ? 'it' : 'them'} eligible.
            </span>
          </div>
        ) : null}
      </Card>

      {!effectiveProfileId ? (
        <EmptyState
          title="No active health profile selected"
          description="Select or create a family health profile to view and compare verified reports."
        />
      ) : !monthRangeError && eligibleReportsQuery.isLoading ? (
        <LoadingState label="Finding eligible laboratory reports in this date range..." />
      ) : !monthRangeError && eligibleReportsQuery.isError ? (
        isUnauthenticatedError(eligibleReportsQuery.error) ? (
          <AuthRequiredState
            featureName="report comparisons"
            onRetry={() => eligibleReportsQuery.refetch()}
          />
        ) : (
          <ErrorState
            title="Unable to load eligible reports"
            message={extractApiErrorMessage(
              eligibleReportsQuery.error,
              'Could not load laboratory reports for the selected date range.'
            )}
            onRetry={() => eligibleReportsQuery.refetch()}
          />
        )
      ) : !monthRangeError && eligibleReports.length === 0 ? (
        <EmptyState
          title={
            hasActiveRangeFilters
              ? 'No eligible reports in the selected period'
              : 'No dated verified laboratory reports available'
          }
          description={
            hasActiveRangeFilters
              ? 'No confirmed laboratory reports for this profile have a report date within the chosen month range and filters.'
              : 'At least two confirmed laboratory reports with printed report dates are required before you can compare results.'
          }
          action={
            hasActiveRangeFilters ? (
              <button
                type="button"
                onClick={clearRangeFilters}
                className="rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] px-3.5 py-2 text-sm font-medium text-[#283A35] hover:bg-[#E5EEE7]"
              >
                Show all confirmed dates
              </button>
            ) : undefined
          }
        />
      ) : !monthRangeError ? (
        <Card className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-[#283A35]">
                Eligible verified reports ({eligibleReports.length})
              </h3>
              <p className="text-xs text-[#78847E]">
                Ordered chronologically from oldest report to newest report. Select
                2, 3, 4, 5, or more reports to compare side by side.
              </p>
            </div>
            {eligibleReports.length >= 2 ? (
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setSelectedReportIds(eligibleReports.map((r) => r.id));
                    setSubmittedRequest(null);
                  }}
                  className="rounded-lg border border-[#E5E9E5] bg-white px-2.5 py-1 text-xs font-medium text-[#283A35] hover:bg-[#F7F8F4]"
                >
                  Select all ({eligibleReports.length})
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setSelectedReportIds([]);
                    setSubmittedRequest(null);
                  }}
                  className="rounded-lg border border-[#E5E9E5] bg-white px-2.5 py-1 text-xs font-medium text-[#78847E] hover:bg-[#F7F8F4]"
                >
                  Clear selection
                </button>
              </div>
            ) : null}
          </div>

          <ul className="divide-y divide-[#E5E9E5] rounded-lg border border-[#E5E9E5] bg-[#FFFFFF]">
            {eligibleReports.map((report) => {
              const isSelected = selectedReportIds.includes(report.id);
              const selectionIndex = isSelected
                ? selectedReports.findIndex((item) => item.id === report.id)
                : -1;
              const patientLabel =
                report.patient_name || report.profile_name || 'Profile patient';
              const typeLabel = report.report_category
                ? `${formatDocumentTypeLabel(report.document_type)} · ${report.report_category}`
                : formatDocumentTypeLabel(report.document_type);
              return (
                <li
                  key={report.id}
                  className={`flex flex-col gap-3 px-4 py-3 sm:flex-row sm:items-center sm:justify-between ${
                    isSelected ? 'bg-[#F7F8F4]/90' : ''
                  }`}
                >
                  <label className="flex min-w-0 cursor-pointer items-start gap-3">
                    <input
                      type="checkbox"
                      checked={isSelected}
                      onChange={() => toggleReportSelection(report.id)}
                      className="mt-1 h-4 w-4 shrink-0 rounded border-[#D4E4DC] text-[#3F806F] focus:ring-[#3F806F]"
                    />
                    <div className="min-w-0 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        {selectionIndex >= 0 ? (
                          <span className="rounded bg-[#3F806F] px-1.5 py-0.5 text-[11px] font-semibold text-white">
                            Report {selectionIndex + 1}
                          </span>
                        ) : null}
                        <span className="break-words text-sm font-semibold text-[#283A35]">
                          {report.display_name}
                        </span>
                        <span className="rounded-full bg-[#E5EEE7] px-2.5 py-0.5 text-xs font-semibold text-[#283A35]">
                          {formatReportDate(report.report_date)}
                        </span>
                      </div>
                      <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-xs text-[#52645C]">
                        <span>
                          Patient:{' '}
                          <span className="font-medium text-[#283A35]">
                            {patientLabel}
                          </span>
                        </span>
                        <span>Type: {typeLabel}</span>
                        <span>
                          {report.verified_record_count} verified{' '}
                          {report.verified_record_count === 1
                            ? 'record'
                            : 'records'}
                        </span>
                      </div>
                      {report.file_name !== report.display_name ? (
                        <p className="break-all text-xs text-[#78847E]">
                          Original file: {report.file_name}
                        </p>
                      ) : null}
                    </div>
                  </label>

                  <button
                    type="button"
                    onClick={() => toggleReportSelection(report.id)}
                    className={`inline-flex shrink-0 items-center gap-1 rounded-lg border px-3 py-1.5 text-xs font-semibold ${
                      isSelected
                        ? 'border-[#3F806F] bg-[#3F806F] text-white'
                        : 'border-[#D4E4DC] bg-white text-[#283A35] hover:bg-[#E5EEE7]'
                    }`}
                  >
                    {isSelected ? <Check className="h-3.5 w-3.5" /> : null}
                    {isSelected ? 'Selected' : 'Include'}
                  </button>
                </li>
              );
            })}
          </ul>

          {eligibleReports.length === 1 ? (
            <div className="rounded-lg border border-amber-200 bg-amber-50/70 px-3.5 py-2.5 text-xs text-amber-900">
              Only 1 verified report falls in this period for this profile. At least
              two confirmed dated reports belonging to the same health profile are
              needed to compare results — broaden the month range or confirm another
              report.
            </div>
          ) : (
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                disabled={!canCompare || comparisonQuery.isFetching}
                onClick={handleCompare}
                className="inline-flex items-center gap-2 rounded-lg bg-[#3F806F] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#356c5e] focus:outline-none focus:ring-2 focus:ring-[#3F806F]/30 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <GitCompareArrows className="h-4 w-4" aria-hidden="true" />
                Compare Selected Reports ({selectedReports.length})
              </button>
              {multiSelectionError ? (
                <p role="alert" className="text-sm text-rose-700">
                  {multiSelectionError}
                </p>
              ) : selectionError ? (
                <p role="alert" className="text-sm text-rose-700">
                  {selectionError}
                </p>
              ) : null}
            </div>
          )}
        </Card>
      ) : null}

      {comparisonQuery.isLoading ? (
        <LoadingState label="Comparing selected reports parameter by parameter..." />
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
              'Could not load longitudinal comparison for the selected reports.'
            )}
            onRetry={() => comparisonQuery.refetch()}
          />
        )
      ) : comparisonData ? (
        <>
          {/* Concise Data-Only Summary Highlights */}
          {summaryHighlights.length > 0 ? (
            <Card className="space-y-2 border-[#D4E4DC] bg-[#E5EEE7]/35">
              <div className="flex items-center gap-2 text-xs font-semibold tracking-wide text-[#283A35] uppercase">
                <Info className="h-4 w-4 text-[#3F806F]" aria-hidden="true" />
                <span>Calculated Longitudinal Summary ({comparisonData.report_count} Reports)</span>
              </div>
              <ul className="space-y-1 text-sm text-[#283A35]">
                {summaryHighlights.map((line, idx) => (
                  <li key={idx}>• {line}</li>
                ))}
              </ul>
              <p className="pt-1 text-xs text-[#52645C]">
                {comparisonData.reference_dataset_policy_note} (Dataset v
                {comparisonData.reference_dataset_version})
              </p>
            </Card>
          ) : null}

          {comparisonData.parameters.length === 0 ? (
            <EmptyState
              title="No verified test parameters to compare"
              description="None of the selected reports contain verified laboratory measurements."
            />
          ) : (
            <section aria-label="Multi-report longitudinal comparison table" className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-semibold text-[#283A35]">
                  Parameter-wise comparison ({comparisonData.parameter_count} parameters across{' '}
                  {comparisonData.report_count} reports)
                </h3>
                <p className="text-xs text-[#78847E]">
                  Overall Change = Latest − Earliest · Consecutive Δ(i) = Value(i) − Value(i−1)
                </p>
              </div>

              <Card padding="none" className="overflow-hidden">
                <div className="overflow-x-auto">
                  <table className="min-w-full divide-y divide-[#E5E9E5] text-left text-sm">
                    <thead className="bg-[#F7F8F4]">
                      <tr>
                        <th
                          scope="col"
                          className="sticky left-0 z-10 min-w-[210px] bg-[#F7F8F4] px-4 py-3 text-xs font-semibold tracking-wide text-[#52645C] uppercase"
                        >
                          Component
                        </th>
                        {comparisonData.reports.map((report, idx) => (
                          <th
                            key={report.id}
                            scope="col"
                            className="min-w-[165px] px-4 py-3 text-xs font-semibold tracking-wide text-[#52645C] uppercase whitespace-nowrap"
                          >
                            <div>Report {idx + 1}</div>
                            <div className="mt-0.5 text-[11px] font-medium normal-case text-[#283A35]">
                              {formatReportDate(report.report_date)}
                            </div>
                          </th>
                        ))}
                        <th
                          scope="col"
                          className="min-w-[140px] px-4 py-3 text-xs font-semibold tracking-wide text-[#52645C] uppercase whitespace-nowrap"
                        >
                          Overall change
                        </th>
                        <th
                          scope="col"
                          className="min-w-[135px] px-4 py-3 text-xs font-semibold tracking-wide text-[#52645C] uppercase whitespace-nowrap"
                        >
                          Trend
                        </th>
                      </tr>
                    </thead>

                    <tbody className="divide-y divide-[#E5E9E5] bg-[#FFFFFF]">
                      {comparisonData.parameters.map((row) => {
                        const overall = formatMultiSignedDelta(
                          row.overall_delta,
                          row.comparison_unit,
                          row.overall_percentage_change
                        );
                        const isExpanded = Boolean(expandedAnalytes[row.analyte_id]);
                        return (
                          <Fragment key={row.analyte_id}>
                            <tr className="transition-colors hover:bg-[#F7F8F4]/60">
                              <td className="sticky left-0 z-10 bg-white px-4 py-3.5 align-top">
                                <div className="font-semibold text-[#283A35]">
                                  {row.component_name}
                                </div>
                                {row.original_test_names.length > 0 ? (
                                  <div className="mt-0.5 text-xs text-[#78847E]">
                                    Matched: {row.original_test_names.join(', ')}
                                  </div>
                                ) : null}
                                {row.warnings.length > 0 ? (
                                  <div className="mt-1 space-y-0.5 text-xs text-amber-800">
                                    {row.warnings.map((w, wIdx) => (
                                      <p key={wIdx}>{w}</p>
                                    ))}
                                  </div>
                                ) : null}
                                <button
                                  type="button"
                                  onClick={() =>
                                    setExpandedAnalytes((prev) => ({
                                      ...prev,
                                      [row.analyte_id]: !prev[row.analyte_id],
                                    }))
                                  }
                                  className="mt-1.5 inline-flex items-center gap-1 text-xs font-medium text-[#3F806F] hover:underline"
                                >
                                  <span>{isExpanded ? 'Hide details' : 'Reference & step details'}</span>
                                  <ChevronDown
                                    className={`h-3.5 w-3.5 transition-transform ${
                                      isExpanded ? 'rotate-180' : ''
                                    }`}
                                    aria-hidden="true"
                                  />
                                </button>
                              </td>

                              {row.cells.map((cell) => {
                                const refDisplay = getReferenceStatusDisplay(
                                  cell.reference_status
                                );
                                const stepDelta = formatMultiSignedDelta(
                                  cell.consecutive_delta,
                                  cell.comparison_unit,
                                  cell.consecutive_pct
                                );
                                return (
                                  <td
                                    key={cell.document_id}
                                    className="px-4 py-3.5 align-top whitespace-nowrap"
                                  >
                                    {!cell.present ? (
                                      <span className="text-sm text-[#78847E]">
                                        Not recorded
                                      </span>
                                    ) : cell.ambiguous ? (
                                      <div>
                                        <span className="font-medium text-amber-900">
                                          {String(cell.raw_value)}
                                          {cell.raw_unit ? ` ${cell.raw_unit}` : ''}
                                        </span>
                                        <div className="mt-0.5 text-xs text-amber-800">
                                          Duplicate entries — review required
                                        </div>
                                      </div>
                                    ) : (
                                      <div className="space-y-1">
                                        <div className="font-semibold text-[#283A35]">
                                          {cell.converted && cell.normalized_value !== null ? (
                                            <>
                                              {cell.normalized_value} {cell.comparison_unit}
                                              <span className="block text-[11px] font-normal text-[#78847E]">
                                                Source: {cell.raw_value} {cell.raw_unit}
                                              </span>
                                            </>
                                          ) : (
                                            <>
                                              {cell.raw_value ?? 'Value unavailable'}
                                              {cell.raw_unit ? ` ${cell.raw_unit}` : ''}
                                            </>
                                          )}
                                        </div>

                                        {cell.consecutive_delta !== null ? (
                                          <div className="text-xs text-[#52645C]">
                                            Δ: {stepDelta.primary}
                                            {stepDelta.percentage ? ` (${stepDelta.percentage})` : ''}
                                          </div>
                                        ) : null}

                                        <div>
                                          <span
                                            className={`inline-block rounded-full border px-2 py-0.5 text-[11px] font-medium ${refDisplay.badgeClass}`}
                                          >
                                            {refDisplay.label}
                                          </span>
                                        </div>
                                      </div>
                                    )}
                                  </td>
                                );
                              })}

                              <td className="px-4 py-3.5 align-top whitespace-nowrap">
                                <div
                                  className={
                                    row.overall_delta !== null
                                      ? 'font-semibold text-[#283A35]'
                                      : 'text-sm text-[#78847E]'
                                  }
                                >
                                  {overall.primary}
                                </div>
                                {overall.percentage ? (
                                  <div className="mt-0.5 text-xs text-[#78847E]">
                                    ({overall.percentage})
                                  </div>
                                ) : null}
                              </td>

                              <td className="px-4 py-3.5 align-top">
                                <TrendBadge row={row} />
                              </td>
                            </tr>

                            {isExpanded ? (
                              <tr className="bg-[#F7F8F4]/70">
                                <td
                                  colSpan={comparisonData.reports.length + 3}
                                  className="px-4 py-3 text-xs text-[#52645C]"
                                >
                                  <p className="mb-2 font-semibold text-[#283A35]">
                                    {row.summary_text}
                                  </p>
                                  <div className="grid gap-2 md:grid-cols-2 lg:grid-cols-3">
                                    {row.cells.map((cell, idx) => (
                                      <div
                                        key={cell.document_id}
                                        className="rounded-lg border border-[#E5E9E5] bg-white p-2.5"
                                      >
                                        <div className="font-semibold text-[#283A35]">
                                          Report {idx + 1} · {formatReportDate(cell.report_date)}
                                        </div>
                                        {cell.present ? (
                                          <div className="mt-1 space-y-0.5">
                                            <div>
                                              Original: {cell.original_test_name} ={' '}
                                              {cell.raw_value} {cell.raw_unit || ''}
                                            </div>
                                            <div>
                                              Reference interval:{' '}
                                              <span className="font-medium text-[#283A35]">
                                                {formatCellReferenceInterval(cell)}
                                              </span>
                                            </div>
                                            <div>
                                              Source: {cell.reference_source_label}
                                              {cell.reference_version
                                                ? ` (${cell.reference_version})`
                                                : ''}
                                            </div>
                                            {cell.reference_reason ? (
                                              <div className="text-amber-800">
                                                {cell.reference_reason}
                                              </div>
                                            ) : null}
                                          </div>
                                        ) : (
                                          <div className="mt-1 text-[#78847E]">
                                            Not recorded in this report.
                                          </div>
                                        )}
                                      </div>
                                    ))}
                                  </div>
                                </td>
                              </tr>
                            ) : null}
                          </Fragment>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </Card>

              {/* Selected Reports Legend */}
              <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
                {comparisonData.reports.map((doc, idx) => (
                  <Card key={doc.id} className="space-y-1.5 bg-[#F7F8F4]/70">
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-xs font-semibold tracking-wide text-[#78847E] uppercase">
                        Report {idx + 1} ({formatReportDate(doc.report_date)})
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
                  </Card>
                ))}
              </div>
            </section>
          )}
        </>
      ) : null}
    </div>
  );
}
