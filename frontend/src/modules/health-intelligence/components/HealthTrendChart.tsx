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
import { CalendarDays, FileText, Info } from 'lucide-react';
import { Card } from '../../../components';
import type { TrendUnitSeries } from '../types/health.types';
import { formatReportDate, formatShortDate } from './recordDisplayUtils';

interface HealthTrendChartProps {
  testName: string;
  unitSeries: TrendUnitSeries;
}

export function HealthTrendChart({
  testName,
  unitSeries,
}: HealthTrendChartProps) {
  const unitLabel = unitSeries.unit?.trim() || 'Unit unspecified';
  const chartData = unitSeries.readings.map((reading, index) => ({
    index,
    label: formatShortDate(reading.report_date),
    value: reading.value,
    unit: reading.unit || '',
    report_date: reading.report_date,
    source_document_name: reading.source_document_display_name || reading.source_document_name,
    document_type: reading.document_type,
    status: reading.status,
  }));

  const hasEnoughPointsForLine = chartData.length >= 2;

  return (
    <Card className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-base font-semibold text-[#283A35]">
            {testName}
          </h3>
          <p className="text-xs text-[#78847E]">
            {unitSeries.readings.length}{' '}
            {unitSeries.readings.length === 1 ? 'verified reading' : 'verified readings'}{' '}
            grouped under this unit without conversion.
          </p>
        </div>
        <span className="rounded-full border border-[#D4E4DC] bg-[#E5EEE7] px-3 py-1 text-xs font-semibold text-[#283A35]">
          Unit: {unitLabel}
        </span>
      </div>

      {hasEnoughPointsForLine ? (
        <div className="h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart
              data={chartData}
              margin={{ top: 12, right: 20, left: 10, bottom: 20 }}
            >
              <CartesianGrid strokeDasharray="3 3" stroke="#E5E9E5" />
              <XAxis
                dataKey="label"
                tick={{ fontSize: 12, fill: '#78847E' }}
                stroke="#D4E4DC"
                label={{
                  value: 'Report Date',
                  position: 'insideBottom',
                  offset: -12,
                  style: { fontSize: 12, fill: '#78847E' },
                }}
              />
              <YAxis
                tick={{ fontSize: 12, fill: '#78847E' }}
                stroke="#D4E4DC"
                domain={['auto', 'auto']}
                label={{
                  value: unitLabel,
                  angle: -90,
                  position: 'insideLeft',
                  style: { fontSize: 12, fill: '#78847E' },
                }}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#FFFFFF',
                  borderRadius: '0.5rem',
                  borderColor: '#E5E9E5',
                  fontSize: '0.75rem',
                  color: '#283A35',
                }}
                formatter={(value: number) => [
                  `${value}${unitSeries.unit ? ` ${unitSeries.unit}` : ''}`,
                  testName,
                ]}
                labelFormatter={(_, payload) => {
                  const point = payload?.[0]?.payload as
                    | {
                        report_date?: string | null;
                        source_document_name?: string | null;
                      }
                    | undefined;
                  if (!point) return '';
                  return `${formatReportDate(point.report_date)} · ${point.source_document_name || 'Unnamed document'}`;
                }}
              />
              <Legend
                verticalAlign="top"
                height={28}
                formatter={() => `${testName} (${unitLabel})`}
              />
              <Line
                type="monotone"
                dataKey="value"
                name={`${testName} (${unitLabel})`}
                stroke="#3F806F"
                strokeWidth={2.5}
                dot={{
                  r: 4,
                  fill: '#3F806F',
                  strokeWidth: 2,
                  stroke: '#FFFFFF',
                }}
                activeDot={{ r: 6, fill: '#283A35' }}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      ) : (
        <div className="flex items-start gap-2.5 rounded-lg border border-[#D4E4DC] bg-[#F7F8F4] px-4 py-3 text-xs text-[#283A35]">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#3F806F]" aria-hidden="true" />
          <span>
            Only one reading was recorded in this unit series; at least two
            readings in the same unit are required to plot a trend line.
          </span>
        </div>
      )}

      {/* Source Report & Date Table */}
      <div className="overflow-x-auto rounded-lg border border-[#E5E9E5]">
        <table className="min-w-full divide-y divide-[#E5E9E5] text-xs">
          <thead className="bg-[#F7F8F4] text-left font-semibold text-[#78847E] uppercase">
            <tr>
              <th className="px-3.5 py-2.5">Report Date</th>
              <th className="px-3.5 py-2.5">Value</th>
              <th className="px-3.5 py-2.5">Status</th>
              <th className="px-3.5 py-2.5">Source Report</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#E5E9E5] bg-[#FFFFFF]">
            {unitSeries.readings.map((reading, idx) => (
              <tr key={`${reading.report_date ?? 'undated'}-${idx}`}>
                <td className="px-3.5 py-2.5 text-[#283A35]">
                  <span className="inline-flex items-center gap-1.5">
                    <CalendarDays className="h-3.5 w-3.5 text-[#3F806F]" aria-hidden="true" />
                    {formatReportDate(reading.report_date)}
                  </span>
                </td>
                <td className="px-3.5 py-2.5 font-semibold text-[#283A35]">
                  {reading.value}
                  {reading.unit ? ` ${reading.unit}` : ''}
                </td>
                <td className="px-3.5 py-2.5 text-[#78847E]">
                  {reading.status || 'Not provided'}
                </td>
                <td className="px-3.5 py-2.5 text-[#78847E]">
                  <span className="inline-flex items-center gap-1.5">
                    <FileText className="h-3.5 w-3.5 text-[#3F806F]" aria-hidden="true" />
                    {reading.source_document_display_name || reading.source_document_name || 'Unnamed report'}
                    {reading.source_document_name &&
                    reading.source_document_display_name &&
                    reading.source_document_display_name !== reading.source_document_name
                      ? ` (${reading.source_document_name})`
                      : ''}
                    {reading.document_type ? ` (${reading.document_type})` : ''}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
