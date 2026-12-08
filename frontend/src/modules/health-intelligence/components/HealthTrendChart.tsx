import { useMemo, useState } from 'react';
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { LineChart as LineChartIcon } from 'lucide-react';
import { Card, EmptyState } from '../../../components';
import type { HealthRecord } from '../types/health.types';
import {
  buildTrendSeries,
  extractTrendMetricOptions,
  formatRecordDate,
} from './recordDisplayUtils';

interface HealthTrendChartProps {
  confirmedRecords: HealthRecord[];
  initialMetricKey?: string;
}

export function HealthTrendChart({
  confirmedRecords,
  initialMetricKey,
}: HealthTrendChartProps) {
  const metricOptions = useMemo(
    () => extractTrendMetricOptions(confirmedRecords),
    [confirmedRecords]
  );

  const [selectedMetricKey, setSelectedMetricKey] = useState<string>(
    initialMetricKey ?? ''
  );

  const activeMetric = useMemo(() => {
    if (metricOptions.length === 0) return null;
    return (
      metricOptions.find((m) => m.metricKey === selectedMetricKey) ??
      metricOptions[0]
    );
  }, [metricOptions, selectedMetricKey]);

  const dataPoints = useMemo(() => {
    if (!activeMetric) return [];
    return buildTrendSeries(
      confirmedRecords,
      activeMetric.metricKey,
      activeMetric.unit
    );
  }, [confirmedRecords, activeMetric]);

  return (
    <Card>
      <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-base font-semibold text-slate-900">
            Longitudinal Measurement Trends
          </h2>
          <p className="text-xs text-slate-500">
            Plots confirmed historical measurements over time with matching units.
          </p>
        </div>

        {metricOptions.length > 0 && activeMetric ? (
          <div className="flex items-center gap-2">
            <label
              htmlFor="trend-metric-select"
              className="text-xs font-medium text-slate-600"
            >
              Metric
            </label>
            <select
              id="trend-metric-select"
              value={activeMetric.metricKey}
              onChange={(e) => setSelectedMetricKey(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-800 focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-500/20"
            >
              {metricOptions.map((option) => (
                <option key={option.metricKey} value={option.metricKey}>
                  {option.label} ({option.unit})
                </option>
              ))}
            </select>
          </div>
        ) : null}
      </div>

      {!activeMetric || dataPoints.length < 2 ? (
        <EmptyState
          icon={<LineChartIcon className="h-5 w-5" aria-hidden="true" />}
          title="Insufficient historical data for trend chart"
          description={
            activeMetric
              ? `At least two confirmed measurements of ${activeMetric.label} (${activeMetric.unit}) on different dates are required to display a trend line. Currently recorded: ${dataPoints.length}.`
              : 'No confirmed numerical health measurements are available yet.'
          }
        />
      ) : (
        <div className="space-y-3">
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart
                data={dataPoints}
                margin={{ top: 12, right: 20, left: 8, bottom: 18 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis
                  dataKey="formattedDate"
                  tick={{ fontSize: 12, fill: '#475569' }}
                  stroke="#cbd5e1"
                  label={{
                    value: 'Record Date',
                    position: 'insideBottom',
                    offset: -10,
                    style: { fontSize: 12, fill: '#64748b' },
                  }}
                />
                <YAxis
                  tick={{ fontSize: 12, fill: '#475569' }}
                  stroke="#cbd5e1"
                  domain={['auto', 'auto']}
                  label={{
                    value: activeMetric.unit,
                    angle: -90,
                    position: 'insideLeft',
                    style: { fontSize: 12, fill: '#64748b' },
                  }}
                />
                <Tooltip
                  contentStyle={{
                    borderRadius: '0.5rem',
                    borderColor: '#cbd5e1',
                    fontSize: '0.75rem',
                  }}
                  formatter={(value: number) => [
                    `${value} ${activeMetric.unit}`,
                    activeMetric.label,
                  ]}
                  labelFormatter={(_, payload) => {
                    const item = payload?.[0]?.payload as
                      | { date?: string; sourceDocumentName?: string }
                      | undefined;
                    if (!item?.date) return '';
                    return `${formatRecordDate(item.date)} · ${item.sourceDocumentName ?? ''}`;
                  }}
                />
                <Legend
                  verticalAlign="top"
                  height={28}
                  formatter={() =>
                    `${activeMetric.label} (${activeMetric.unit})`
                  }
                />
                <Line
                  type="monotone"
                  dataKey="value"
                  name={`${activeMetric.label} (${activeMetric.unit})`}
                  stroke="#0d9488"
                  strokeWidth={2.5}
                  dot={{ r: 4, fill: '#0d9488', strokeWidth: 2, stroke: '#ffffff' }}
                  activeDot={{ r: 6, fill: '#0284c7' }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>

          <p className="text-xs text-slate-500">
            Showing {dataPoints.length} confirmed data points in{' '}
            <span className="font-medium text-slate-700">
              {activeMetric.unit}
            </span>
            . Trend lines connect recorded measurements only and do not provide
            clinical interpretation.
          </p>
        </div>
      )}
    </Card>
  );
}
