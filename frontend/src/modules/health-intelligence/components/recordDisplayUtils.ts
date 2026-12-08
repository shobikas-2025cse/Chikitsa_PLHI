import type {
  ChangeDirection,
  HealthMeasurement,
  HealthRecord,
  RecordType,
  ReportComparisonResult,
  ReportComparisonRow,
  TrendDataPoint,
  TrendMetricOption,
} from '../types/health.types';

export const RECORD_TYPE_LABELS: Record<RecordType, string> = {
  lab_report: 'Lab Report',
  vital_check: 'Vital Check',
  clinical_note: 'Clinical Summary',
  imaging_summary: 'Imaging Summary',
  medication_review: 'Medication Record',
};

export function formatRecordDate(isoDate: string): string {
  const parsed = new Date(`${isoDate}T00:00:00`);
  if (Number.isNaN(parsed.getTime())) {
    return isoDate;
  }
  return parsed.toLocaleDateString('en-US', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  });
}

export function formatShortDate(isoDate: string): string {
  const parsed = new Date(`${isoDate}T00:00:00`);
  if (Number.isNaN(parsed.getTime())) {
    return isoDate;
  }
  return parsed.toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: '2-digit',
  });
}

export function formatDateTime(isoDateTime: string): string {
  const parsed = new Date(isoDateTime);
  if (Number.isNaN(parsed.getTime())) {
    return isoDateTime;
  }
  return parsed.toLocaleString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  });
}

function normalizeUnit(unit: string): string {
  return unit.trim().toLowerCase();
}

/**
 * Only measurements with identical metric keys and compatible units
 * are eligible for numerical comparison.
 */
export function areUnitsCompatible(unitA: string, unitB: string): boolean {
  return normalizeUnit(unitA) === normalizeUnit(unitB);
}

/**
 * Builds a side-by-side comparison between a previous and latest confirmed report.
 * Never assigns medical good/bad judgements to directional changes.
 */
export function buildReportComparison(
  previousReport: HealthRecord | null,
  latestReport: HealthRecord | null,
  isDemoData: boolean
): ReportComparisonResult {
  if (!previousReport && !latestReport) {
    return {
      previousReport: null,
      latestReport: null,
      rows: [],
      isDemoData,
    };
  }

  const prevMap = new Map<string, HealthMeasurement>();
  for (const item of previousReport?.measurements ?? []) {
    prevMap.set(item.metricKey, item);
  }

  const latestMap = new Map<string, HealthMeasurement>();
  for (const item of latestReport?.measurements ?? []) {
    latestMap.set(item.metricKey, item);
  }

  const allMetricKeys = Array.from(
    new Set([...prevMap.keys(), ...latestMap.keys()])
  );

  const rows: ReportComparisonRow[] = allMetricKeys.map((metricKey) => {
    const prev = prevMap.get(metricKey);
    const latest = latestMap.get(metricKey);
    const label = latest?.label ?? prev?.label ?? metricKey;

    if (!prev || !latest) {
      return {
        metricKey,
        label,
        previousValue: prev?.value ?? null,
        previousUnit: prev?.unit ?? null,
        latestValue: latest?.value ?? null,
        latestUnit: latest?.unit ?? null,
        unit: latest?.unit ?? prev?.unit ?? null,
        comparable: false,
        incompatibilityReason: !prev
          ? 'Not recorded in previous report'
          : 'Not recorded in latest report',
        changeDirection: 'missing_data',
        delta: null,
      };
    }

    if (!areUnitsCompatible(prev.unit, latest.unit)) {
      return {
        metricKey,
        label,
        previousValue: prev.value,
        previousUnit: prev.unit,
        latestValue: latest.value,
        latestUnit: latest.unit,
        unit: null,
        comparable: false,
        incompatibilityReason: `Unit mismatch (${prev.unit} vs ${latest.unit})`,
        changeDirection: 'not_comparable',
        delta: null,
      };
    }

    const rawDelta = Number((latest.value - prev.value).toFixed(2));
    let changeDirection: ChangeDirection = 'unchanged';
    if (rawDelta > 0) {
      changeDirection = 'increased';
    } else if (rawDelta < 0) {
      changeDirection = 'decreased';
    }

    return {
      metricKey,
      label,
      previousValue: prev.value,
      previousUnit: prev.unit,
      latestValue: latest.value,
      latestUnit: latest.unit,
      unit: latest.unit,
      comparable: true,
      changeDirection,
      delta: rawDelta,
    };
  });

  return {
    previousReport,
    latestReport,
    rows,
    isDemoData,
  };
}

/**
 * Extracts available trend metrics from confirmed (verified) records only.
 * Excludes metrics whose units are inconsistent across records so charts never
 * mix incompatible units on one Y-axis.
 */
export function extractTrendMetricOptions(
  confirmedRecords: HealthRecord[]
): TrendMetricOption[] {
  const grouped = new Map<
    string,
    { label: string; units: Set<string> }
  >();

  for (const record of confirmedRecords) {
    if (record.verificationStatus !== 'verified') continue;
    for (const m of record.measurements) {
      const entry = grouped.get(m.metricKey) ?? {
        label: m.label,
        units: new Set<string>(),
      };
      entry.units.add(m.unit);
      grouped.set(m.metricKey, entry);
    }
  }

  const options: TrendMetricOption[] = [];
  for (const [metricKey, info] of grouped.entries()) {
    const [primaryUnit] = Array.from(info.units);
    if (primaryUnit) {
      options.push({
        metricKey,
        label: info.label,
        unit: primaryUnit,
      });
    }
  }

  return options;
}

/**
 * Builds chronological trend points for a single metric and unit from confirmed records.
 */
export function buildTrendSeries(
  confirmedRecords: HealthRecord[],
  metricKey: string,
  expectedUnit: string
): TrendDataPoint[] {
  const verifiedSorted = [...confirmedRecords]
    .filter((r) => r.verificationStatus === 'verified')
    .sort((a, b) => a.recordDate.localeCompare(b.recordDate));

  const points: TrendDataPoint[] = [];

  for (const record of verifiedSorted) {
    const match = record.measurements.find(
      (m) =>
        m.metricKey === metricKey && areUnitsCompatible(m.unit, expectedUnit)
    );
    if (match) {
      points.push({
        date: record.recordDate,
        formattedDate: formatShortDate(record.recordDate),
        value: match.value,
        unit: match.unit,
        sourceDocumentName: record.sourceDocumentName,
        recordId: record.id,
      });
    }
  }

  return points;
}
