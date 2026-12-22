import type {
  ComparisonRow,
  ComparisonValueSide,
  LongitudinalTrendType,
  MultiComparisonCell,
  MultiComparisonParameterRow,
  ReferenceStatusType,
  TimelineReport,
  VerifiedHealthRecord,
} from '../types/health.types';

export type ComparisonKind =
  | 'matched'
  | 'unit_mismatch'
  | 'previous_only'
  | 'latest_only'
  | 'ambiguous';
export type ComparisonDirection = 'increased' | 'decreased' | 'unchanged' | 'unavailable';

export interface ReportComparisonRow {
  key: string;
  testName: string;
  kind: ComparisonKind;
  previous: VerifiedHealthRecord[];
  latest: VerifiedHealthRecord[];
  direction?: ComparisonDirection;
  absoluteDifference?: number;
}

export type ValueChangeTone =
  | 'increased'
  | 'decreased'
  | 'unchanged'
  | 'warning'
  | 'muted';

export interface ComparisonDifferenceDisplay {
  primary: string;
  percentage: string | null;
  note: string | null;
}

export interface ComparisonValueChangeDisplay {
  label: string;
  tone: ValueChangeTone;
}

export interface ComparisonCellDisplay {
  primary: string;
  status: string | null;
  isMissing: boolean;
  isDuplicate: boolean;
}

export function isComparableLabReport(report: TimelineReport): boolean {
  if (!report.reportDate) return false;
  if (!report.documentType) return true;
  const normalized = report.documentType.trim().toLowerCase();
  return normalized === 'lab' || normalized === 'lab_report';
}

const MONTH_PATTERN = /^(\d{4})-(0[1-9]|1[0-2])$/;
const MONTH_NAMES = [
  'January',
  'February',
  'March',
  'April',
  'May',
  'June',
  'July',
  'August',
  'September',
  'October',
  'November',
  'December',
];

export function formatMonthLabel(monthValue: string): string {
  const match = MONTH_PATTERN.exec(monthValue.trim());
  if (!match) return monthValue;
  const year = match[1];
  const monthIdx = Number(match[2]) - 1;
  return `${MONTH_NAMES[monthIdx] ?? match[2]} ${year}`;
}

export function validateMonthRange(
  fromMonth: string,
  toMonth: string
): string | null {
  const from = fromMonth.trim();
  const to = toMonth.trim();
  if (from && !MONTH_PATTERN.test(from)) {
    return 'From Month must use YYYY-MM format.';
  }
  if (to && !MONTH_PATTERN.test(to)) {
    return 'To Month must use YYYY-MM format.';
  }
  if (from && to && from > to) {
    return 'From Month cannot be later than To Month. Choose an earlier start month or a later end month.';
  }
  return null;
}

export interface ComparablePairCandidate {
  id: string;
  profile_id?: string | null;
  documentType?: string | null;
  document_type?: string | null;
  reportDate?: string | null;
  report_date?: string | null;
}

export function validateReportPairForComparison(
  first: ComparablePairCandidate | null,
  second: ComparablePairCandidate | null
): string | null {
  if (!first || !second) {
    return 'Select two confirmed laboratory reports to compare.';
  }
  if (first.id === second.id) {
    return 'Choose two distinct reports to compare.';
  }
  const firstType = (first.document_type ?? first.documentType ?? 'lab_report')
    .trim()
    .toLowerCase();
  const secondType = (second.document_type ?? second.documentType ?? 'lab_report')
    .trim()
    .toLowerCase();
  if (
    !['lab', 'lab_report'].includes(firstType) ||
    !['lab', 'lab_report'].includes(secondType)
  ) {
    return 'Only laboratory reports can be compared here.';
  }
  if (
    first.profile_id &&
    second.profile_id &&
    first.profile_id !== second.profile_id
  ) {
    return 'Reports from different health profiles cannot be compared. Select two reports belonging to the same profile.';
  }
  const firstDate = (first.report_date ?? first.reportDate ?? '').trim();
  const secondDate = (second.report_date ?? second.reportDate ?? '').trim();
  if (!firstDate || !secondDate) {
    return 'Both selected reports need a report date to compare chronologically.';
  }
  return null;
}

export function orderReportsChronologically<
  T extends { reportDate?: string | null; report_date?: string | null }
>(first: T, second: T): { older: T; newer: T; swapped: boolean } {
  const firstDate = (first.report_date ?? first.reportDate)?.slice(0, 10) ?? '';
  const secondDate =
    (second.report_date ?? second.reportDate)?.slice(0, 10) ?? '';
  if (firstDate && secondDate && firstDate > secondDate) {
    return { older: second, newer: first, swapped: true };
  }
  return { older: first, newer: second, swapped: false };
}

export function formatComparisonCell(
  sides: ComparisonValueSide[],
  isMissingSide: boolean
): ComparisonCellDisplay {
  if (isMissingSide || sides.length === 0) {
    return {
      primary: 'Not recorded',
      status: null,
      isMissing: true,
      isDuplicate: false,
    };
  }
  if (sides.length > 1) {
    const formattedValues = sides
      .map((item) => {
        const val = item.value ?? 'Value unavailable';
        return item.unit ? `${val} ${item.unit}` : String(val);
      })
      .join(', ');
    return {
      primary: formattedValues,
      status: null,
      isMissing: false,
      isDuplicate: true,
    };
  }
  const [single] = sides;
  const valueText =
    single.value === null || single.value === undefined
      ? 'Value unavailable'
      : String(single.value);
  return {
    primary: single.unit ? `${valueText} ${single.unit}` : valueText,
    status: single.status || null,
    isMissing: false,
    isDuplicate: false,
  };
}

function formatSingleRange(side: ComparisonValueSide | undefined): string | null {
  if (!side) return null;
  const { reference_min: min, reference_max: max } = side;
  if (min == null && max == null) return null;
  const rangeText =
    min == null
      ? `≤ ${max}`
      : max == null
        ? `≥ ${min}`
        : `${min} – ${max}`;
  return side.unit ? `${rangeText} ${side.unit}` : rangeText;
}

export function formatRowReferenceRange(row: ComparisonRow): string | null {
  const prevRange =
    row.previous.length === 1 ? formatSingleRange(row.previous[0]) : null;
  const latRange =
    row.latest.length === 1 ? formatSingleRange(row.latest[0]) : null;
  if (!prevRange && !latRange) return null;
  if (prevRange && latRange && prevRange !== latRange) {
    return `Ref: Report 1 (${prevRange}) · Report 2 (${latRange})`;
  }
  return `Ref: ${latRange ?? prevRange}`;
}

export function formatComparisonDifference(
  row: ComparisonRow
): ComparisonDifferenceDisplay {
  if (row.kind === 'matched') {
    if (row.difference === null) {
      return {
        primary: 'Unavailable',
        percentage: null,
        note: 'Numeric value missing',
      };
    }
    const unit = row.latest[0]?.unit ?? row.previous[0]?.unit ?? '';
    const diffRounded = Number(row.difference.toPrecision(12));
    const sign = diffRounded > 0 ? '+' : '';
    const primary = `${sign}${diffRounded}${unit ? ` ${unit}` : ''}`;
    const percentage =
      row.percentage_change !== null && diffRounded !== 0
        ? `${row.percentage_change > 0 ? '+' : ''}${row.percentage_change.toFixed(1)}%`
        : null;
    return { primary, percentage, note: null };
  }
  if (row.kind === 'unit_mismatch') {
    const prevUnit = row.previous[0]?.unit || 'missing';
    const latUnit = row.latest[0]?.unit || 'missing';
    return {
      primary: 'Not calculated',
      percentage: null,
      note: `Units differ (${prevUnit} vs ${latUnit})`,
    };
  }
  if (row.kind === 'ambiguous') {
    return {
      primary: 'Not calculated',
      percentage: null,
      note: 'Multiple results found',
    };
  }
  return {
    primary: '—',
    percentage: null,
    note: 'Single report only',
  };
}

export function getValueChangeDisplay(
  row: ComparisonRow
): ComparisonValueChangeDisplay {
  if (row.kind === 'matched') {
    if (row.difference === null) {
      return { label: 'Unavailable', tone: 'muted' };
    }
    if (row.difference > 0) {
      return { label: 'Increased', tone: 'increased' };
    }
    if (row.difference < 0) {
      return { label: 'Decreased', tone: 'decreased' };
    }
    return { label: 'Unchanged', tone: 'unchanged' };
  }
  if (row.kind === 'unit_mismatch') {
    return { label: 'Unit mismatch', tone: 'warning' };
  }
  if (row.kind === 'ambiguous') {
    return { label: 'Needs review', tone: 'warning' };
  }
  if (row.kind === 'previous_only') {
    return { label: 'Report 1 only', tone: 'muted' };
  }
  return { label: 'Report 2 only', tone: 'muted' };
}

export function normalizeTestName(value: string | null): string {
  return (value ?? '')
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^\p{L}\p{N}]+/gu, ' ')
    .trim()
    .replace(/\s+/g, ' ');
}

/** Preserve unit capitalization because symbols such as m and M can differ. */
function normalizeUnit(value: string | null): string | null {
  if (!value?.trim()) return null;
  return value.trim().replace(/[\u03bc\u00b5]/g, 'u').replace(/\s+/g, '');
}

function parseNumericValue(value: VerifiedHealthRecord['value']): number | null {
  if (typeof value === 'number') return Number.isFinite(value) ? value : null;
  if (typeof value !== 'string' || !value.trim()) return null;
  const candidate = value.trim();
  if (!/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i.test(candidate)) return null;
  const parsed = Number(candidate);
  return Number.isFinite(parsed) ? parsed : null;
}

function comparisonValue(
  previous: VerifiedHealthRecord,
  latest: VerifiedHealthRecord
): Pick<ReportComparisonRow, 'direction' | 'absoluteDifference'> {
  const previousValue = parseNumericValue(previous.value);
  const latestValue = parseNumericValue(latest.value);
  if (previousValue === null || latestValue === null) return { direction: 'unavailable' };
  const delta = latestValue - previousValue;
  return {
    direction: delta > 0 ? 'increased' : delta < 0 ? 'decreased' : 'unchanged',
    absoluteDifference: Number(Math.abs(delta).toPrecision(12)),
  };
}

export function compareReports(
  previousReport: TimelineReport,
  latestReport: TimelineReport
): ReportComparisonRow[] {
  const previousByName = new Map<string, VerifiedHealthRecord[]>();
  const latestByName = new Map<string, VerifiedHealthRecord[]>();
  const add = (target: Map<string, VerifiedHealthRecord[]>, record: VerifiedHealthRecord) => {
    const normalized = normalizeTestName(record.test_name);
    // Missing names must never match one another.
    const key = normalized || `unnamed:${record.id}`;
    target.set(key, [...(target.get(key) ?? []), record]);
  };
  previousReport.results.forEach((record) => add(previousByName, record));
  latestReport.results.forEach((record) => add(latestByName, record));

  const keys = new Set([...previousByName.keys(), ...latestByName.keys()]);
  const rows: ReportComparisonRow[] = [];
  for (const key of keys) {
    const previous = previousByName.get(key) ?? [];
    const latest = latestByName.get(key) ?? [];
    const testName = previous[0]?.test_name || latest[0]?.test_name || 'Unnamed test';

    if (!previous.length) {
      latest.forEach((record) => rows.push({
        key: `latest-${record.id}`, testName: record.test_name || testName,
        kind: 'latest_only', previous: [], latest: [record],
      }));
      continue;
    }
    if (!latest.length) {
      previous.forEach((record) => rows.push({
        key: `previous-${record.id}`, testName: record.test_name || testName,
        kind: 'previous_only', previous: [record], latest: [],
      }));
      continue;
    }
    if (previous.length !== 1 || latest.length !== 1) {
      rows.push({ key, testName, kind: 'ambiguous', previous, latest });
      continue;
    }

    const [previousRecord] = previous;
    const [latestRecord] = latest;
    const previousUnit = normalizeUnit(previousRecord.unit);
    const latestUnit = normalizeUnit(latestRecord.unit);
    if (!previousUnit || previousUnit !== latestUnit) {
      rows.push({ key, testName, kind: 'unit_mismatch', previous, latest });
      continue;
    }
    rows.push({
      key, testName, kind: 'matched', previous, latest,
      ...comparisonValue(previousRecord, latestRecord),
    });
  }

  return rows.sort((a, b) => a.testName.localeCompare(b.testName));
}

export interface MultiSelectionValidationInput {
  id: string;
  profile_id?: string | null;
  document_type?: string | null;
  report_date?: string | null;
}

export function validateMultiReportSelection(
  reports: MultiSelectionValidationInput[]
): string | null {
  const uniqueIds = new Set(reports.map((r) => r.id));
  if (uniqueIds.size < 2) {
    return 'Select at least two distinct verified laboratory reports to compare.';
  }
  const profileIds = new Set(
    reports.map((r) => r.profile_id).filter((id): id is string => Boolean(id))
  );
  if (profileIds.size > 1) {
    return 'Reports from different family health profiles cannot be combined. Filter by one health profile.';
  }
  for (const rep of reports) {
    const dt = (rep.document_type ?? 'lab_report').trim().toLowerCase();
    if (!['lab', 'lab_report'].includes(dt)) {
      return 'Only laboratory reports can be compared here.';
    }
    if (!rep.report_date?.trim()) {
      return 'All selected reports require printed report dates.';
    }
  }
  return null;
}

export function formatMultiSignedDelta(
  delta: number | null,
  unit: string | null,
  pct: number | null
): { primary: string; percentage: string | null } {
  if (delta === null || !Number.isFinite(delta)) {
    return { primary: 'Not calculated', percentage: null };
  }
  const rounded = Number(delta.toPrecision(12));
  const sign = rounded > 0 ? '+' : '';
  const unitPart = unit ? ` ${unit}` : '';
  const percentage =
    pct !== null && rounded !== 0
      ? `${pct > 0 ? '+' : ''}${pct.toFixed(1)}%`
      : null;
  return {
    primary: `${sign}${rounded}${unitPart}`,
    percentage,
  };
}

export function getTrendDisplay(trend: LongitudinalTrendType): {
  label: string;
  tone: ValueChangeTone;
} {
  switch (trend) {
    case 'increasing':
      return { label: 'Increasing', tone: 'increased' };
    case 'decreasing':
      return { label: 'Decreased', tone: 'decreased' };
    case 'stable':
      return { label: 'Stable', tone: 'unchanged' };
    case 'fluctuating':
      return { label: 'Fluctuating', tone: 'warning' };
    default:
      return { label: 'Insufficient data', tone: 'muted' };
  }
}

export function getReferenceStatusDisplay(status: ReferenceStatusType): {
  label: string;
  badgeClass: string;
} {
  switch (status) {
    case 'below':
      return {
        label: 'Below range',
        badgeClass: 'border-amber-200 bg-amber-50 text-amber-900',
      };
    case 'above':
      return {
        label: 'Above range',
        badgeClass: 'border-rose-200 bg-rose-50 text-rose-900',
      };
    case 'within':
      return {
        label: 'Within range',
        badgeClass: 'border-[#D4E4DC] bg-[#E5EEE7] text-[#283A35]',
      };
    default:
      return {
        label: 'Range unavailable',
        badgeClass: 'border-[#E5E9E5] bg-[#F7F8F4] text-[#78847E]',
      };
  }
}

export function formatCellReferenceInterval(cell: MultiComparisonCell): string {
  if (cell.reference_min == null && cell.reference_max == null) {
    return 'Reference range unavailable';
  }
  const unit = cell.reference_unit ? ` ${cell.reference_unit}` : '';
  if (cell.reference_min == null) {
    return `≤ ${cell.reference_max}${unit}`;
  }
  if (cell.reference_max == null) {
    return `≥ ${cell.reference_min}${unit}`;
  }
  return `${cell.reference_min} – ${cell.reference_max}${unit}`;
}

export function buildMultiSummaryHighlights(
  parameters: MultiComparisonParameterRow[],
  maxItems = 5
): string[] {
  return parameters
    .filter((row) => row.trend !== 'insufficient_data' || !row.unit_compatible)
    .slice(0, maxItems)
    .map((row) => row.summary_text);
}
