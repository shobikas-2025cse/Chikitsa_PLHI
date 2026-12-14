import type {
  ComparisonRow,
  ComparisonValueSide,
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

export function orderReportsChronologically(
  first: TimelineReport,
  second: TimelineReport
): { older: TimelineReport; newer: TimelineReport; swapped: boolean } {
  const firstDate = first.reportDate?.slice(0, 10) ?? '';
  const secondDate = second.reportDate?.slice(0, 10) ?? '';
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
