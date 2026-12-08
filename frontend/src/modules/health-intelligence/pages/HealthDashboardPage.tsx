import { useMemo } from 'react';
import { Link } from 'react-router-dom';
import { BotMessageSquare, CalendarClock } from 'lucide-react';
import {
  DemoDataBanner,
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
} from '../../../components';
import { useDocumentTitle } from '../../../hooks/useDocumentTitle';
import { HealthTrendChart } from '../components/HealthTrendChart';
import { LatestReportsList } from '../components/LatestReportsList';
import { MetricCard } from '../components/MetricCard';
import { RecentActivityFeed } from '../components/RecentActivityFeed';
import { ReportComparisonCard } from '../components/ReportComparisonCard';
import { formatRecordDate } from '../components/recordDisplayUtils';
import { useHealthDashboard } from '../hooks/useHealthDashboard';
import type { HealthMeasurement } from '../types/health.types';

interface HighlightMetric {
  measurement: HealthMeasurement;
  recordDate: string;
  sourceDocumentName: string;
  isDemoData: boolean;
}

export function HealthDashboardPage() {
  useDocumentTitle('Health Dashboard');
  const { overviewQuery, comparisonQuery } = useHealthDashboard();

  const keyMetrics = useMemo<HighlightMetric[]>(() => {
    const records = overviewQuery.data?.confirmedRecords ?? [];
    const latestByMetricKey = new Map<string, HighlightMetric>();

    // Confirmed records are sorted newest-first, so first occurrence per key is latest
    for (const record of records) {
      if (record.verificationStatus !== 'verified') continue;
      for (const measurement of record.measurements) {
        if (!latestByMetricKey.has(measurement.metricKey)) {
          latestByMetricKey.set(measurement.metricKey, {
            measurement,
            recordDate: record.recordDate,
            sourceDocumentName: record.sourceDocumentName,
            isDemoData: record.isDemoData,
          });
        }
      }
    }

    return Array.from(latestByMetricKey.values()).slice(0, 4);
  }, [overviewQuery.data]);

  const overview = overviewQuery.data;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Health Dashboard"
        subtitle="Confirmed longitudinal health records, key measurements, and trend visualizations."
        actions={
          <>
            <Link
              to="/health/timeline"
              className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              <CalendarClock className="h-4 w-4 text-teal-600" aria-hidden="true" />
              Health Timeline
            </Link>
            <Link
              to="/health/copilot"
              className="inline-flex items-center gap-2 rounded-lg bg-teal-600 px-3.5 py-2 text-sm font-medium text-white hover:bg-teal-700"
            >
              <BotMessageSquare className="h-4 w-4" aria-hidden="true" />
              Ask Personal Copilot
            </Link>
          </>
        }
      />

      {overview?.isDemoData ?? true ? <DemoDataBanner /> : null}

      {overviewQuery.isLoading ? (
        <LoadingState label="Loading confirmed health dashboard..." />
      ) : overviewQuery.isError ? (
        <ErrorState
          message={
            overviewQuery.error instanceof Error
              ? overviewQuery.error.message
              : 'Failed to load health overview.'
          }
          onRetry={() => overviewQuery.refetch()}
        />
      ) : !overview || overview.confirmedRecords.length === 0 ? (
        <EmptyState
          title="No confirmed health records yet"
          description="Once uploaded medical documents pass verification, your confirmed health overview, charts, and comparisons will appear here."
          action={
            <Link
              to="/health/timeline"
              className="inline-flex items-center gap-2 rounded-lg bg-teal-600 px-4 py-2 text-sm font-medium text-white hover:bg-teal-700"
            >
              Inspect Health Timeline
            </Link>
          }
        />
      ) : (
        <>
          {/* Health Records Overview Cards */}
          <section aria-label="Health records overview">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <MetricCard
                label="Confirmed Records"
                value={overview.totalConfirmedRecords}
                sublabel="Verified by upstream module"
                isDemoData={overview.isDemoData}
              />
              <MetricCard
                label="Pending Verification"
                value={overview.pendingVerificationCount}
                sublabel="Excluded from confirmed charts"
                isDemoData={overview.isDemoData}
              />
              <MetricCard
                label="Latest Confirmed Date"
                value={
                  overview.latestConfirmedDate
                    ? formatRecordDate(overview.latestConfirmedDate)
                    : '—'
                }
                sublabel="Most recent verified entry"
                isDemoData={overview.isDemoData}
              />
              <MetricCard
                label="Tracked Metrics"
                value={overview.trackedMetricsCount}
                sublabel="Distinct recorded measurements"
                isDemoData={overview.isDemoData}
              />
            </div>
          </section>

          {/* Important Recorded Health Metrics */}
          {keyMetrics.length > 0 ? (
            <section aria-label="Important recorded health metrics" className="space-y-3">
              <div>
                <h2 className="text-base font-semibold text-slate-900">
                  Latest Recorded Health Metrics
                </h2>
                <p className="text-xs text-slate-500">
                  Most recent confirmed values with source document attribution.
                </p>
              </div>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                {keyMetrics.map((item) => (
                  <MetricCard
                    key={item.measurement.id}
                    label={item.measurement.label}
                    value={item.measurement.value}
                    unit={item.measurement.unit}
                    recordedDate={item.recordDate}
                    sourceDocumentName={item.sourceDocumentName}
                    isDemoData={item.isDemoData}
                  />
                ))}
              </div>
            </section>
          ) : null}

          {/* Trend Visualization & Report Comparison */}
          <HealthTrendChart
            confirmedRecords={overview.confirmedRecords}
            initialMetricKey="fasting_glucose"
          />

          {comparisonQuery.isLoading ? (
            <LoadingState label="Preparing report comparison..." />
          ) : comparisonQuery.isError ? (
            <ErrorState
              title="Unable to compare reports"
              message={
                comparisonQuery.error instanceof Error
                  ? comparisonQuery.error.message
                  : 'Report comparison could not be loaded.'
              }
              onRetry={() => comparisonQuery.refetch()}
            />
          ) : (
            <ReportComparisonCard comparison={comparisonQuery.data} />
          )}

          {/* Latest Confirmed Reports & Recent Activity */}
          <div className="grid gap-6 lg:grid-cols-3">
            <div className="lg:col-span-2">
              <LatestReportsList records={overview.confirmedRecords} />
            </div>
            <div>
              <RecentActivityFeed items={overview.recentActivity} />
            </div>
          </div>
        </>
      )}
    </div>
  );
}
