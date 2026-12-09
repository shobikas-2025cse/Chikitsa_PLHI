import React from 'react';
import type { SymptomSummary, SymptomTrends as SymptomTrendsType, TrendBucketUnit } from '../../types/symptoms';

interface SymptomTrendsProps {
  summary: SymptomSummary | null;
  trends: SymptomTrendsType | null;
  bucket: TrendBucketUnit;
  onBucketChange: (bucket: TrendBucketUnit) => void;
}

export const SymptomTrends: React.FC<SymptomTrendsProps> = ({
  summary,
  trends,
  bucket,
  onBucketChange,
}) => {
  const buckets = trends?.buckets ?? [];
  const maxCount = Math.max(1, ...buckets.map((b) => b.total_count));

  return (
    <section aria-label="Symptom trends and summary" className="space-y-4 rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">Summary &amp; Trends</h2>
          <p className="text-xs text-slate-700">
            These charts show only what you reported. They are not medical conclusions.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <label htmlFor="trend-bucket-select" className="text-xs font-medium text-slate-800">
            Group by
          </label>
          <select
            id="trend-bucket-select"
            value={bucket}
            onChange={(e) => onBucketChange(e.target.value as TrendBucketUnit)}
            className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-sm text-slate-900"
          >
            <option value="day">Day</option>
            <option value="week">Week</option>
            <option value="month">Month</option>
          </select>
        </div>
      </div>

      {summary && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
            <div className="text-xs text-slate-600">Total entries</div>
            <div className="mt-1 text-2xl font-bold text-slate-900">{summary.total_entries}</div>
          </div>
          <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
            <div className="text-xs text-slate-600">Last 30 days</div>
            <div className="mt-1 text-2xl font-bold text-slate-900">{summary.entries_last_30_days}</div>
          </div>
          <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
            <div className="text-xs text-slate-600">Severity breakdown</div>
            <div className="mt-1 space-y-0.5 text-xs text-slate-800">
              <div>○ Mild: {summary.severity_counts.mild}</div>
              <div>◐ Moderate: {summary.severity_counts.moderate}</div>
              <div>▲ Severe: {summary.severity_counts.severe}</div>
            </div>
          </div>
          <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
            <div className="text-xs text-slate-600">Most frequent</div>
            {summary.top_symptoms.length === 0 ? (
              <div className="mt-1 text-xs text-slate-600">No entries yet</div>
            ) : (
              <ul className="mt-1 space-y-0.5 text-xs text-slate-800">
                {summary.top_symptoms.slice(0, 3).map((item) => (
                  <li key={item.symptom_name} className="truncate">
                    {item.symptom_name} ({item.count})
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      )}

      {buckets.length > 0 && (
        <div className="overflow-x-auto pt-2">
          <svg
            role="img"
            aria-label="Reported symptom counts over time"
            viewBox={`0 0 ${Math.max(360, buckets.length * 36)} 140`}
            className="h-40 w-full min-w-[320px]"
          >
            {buckets.map((b, idx) => {
              const barWidth = 22;
              const gap = 14;
              const x = idx * (barWidth + gap) + 12;
              const chartHeight = 95;
              const scale = chartHeight / maxCount;
              const mildH = b.mild_count * scale;
              const modH = b.moderate_count * scale;
              const sevH = b.severe_count * scale;
              const yMild = 110 - mildH;
              const yMod = yMild - modH;
              const ySev = yMod - sevH;
              return (
                <g key={b.bucket_start}>
                  <title>{`${b.bucket_start}: ${b.total_count} total (Mild ${b.mild_count}, Moderate ${b.moderate_count}, Severe ${b.severe_count})`}</title>
                  <rect x={x} y={15} width={barWidth} height={95} fill="#f1f5f9" rx={2} />
                  {mildH > 0 && <rect x={x} y={yMild} width={barWidth} height={mildH} fill="#047857" />}
                  {modH > 0 && <rect x={x} y={yMod} width={barWidth} height={modH} fill="#d97706" />}
                  {sevH > 0 && <rect x={x} y={ySev} width={barWidth} height={sevH} fill="#be123c" />}
                  <text
                    x={x + barWidth / 2}
                    y={128}
                    textAnchor="middle"
                    fontSize="8"
                    fill="#334155"
                  >
                    {b.bucket_start.slice(5)}
                  </text>
                </g>
              );
            })}
          </svg>
          <div className="mt-1 flex flex-wrap gap-4 text-xs text-slate-700">
            <span>○ Mild (green)</span>
            <span>◐ Moderate (amber)</span>
            <span>▲ Severe (red)</span>
          </div>
        </div>
      )}
    </section>
  );
};
