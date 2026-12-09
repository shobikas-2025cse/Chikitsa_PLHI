import type { TimelineReport, VerifiedHealthRecord } from '../services/healthIntelligenceService';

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
