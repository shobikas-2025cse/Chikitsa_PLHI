import { useState } from 'react';
import { Link } from 'react-router-dom';
import { BotMessageSquare, GitCompare, ListFilter } from 'lucide-react';
import {
  DemoDataBanner,
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
} from '../../../components';
import { useDocumentTitle } from '../../../hooks/useDocumentTitle';
import { RecordDetailPanel } from '../components/RecordDetailPanel';
import { ReportComparisonCard } from '../components/ReportComparisonCard';
import { TimelineFilters } from '../components/TimelineFilters';
import { TimelineRecordCard } from '../components/TimelineRecordCard';
import { useHealthTimeline } from '../hooks/useHealthTimeline';

type TimelineViewTab = 'timeline' | 'compare';

export function HealthTimelinePage() {
  useDocumentTitle('Health Timeline');
  const [activeTab, setActiveTab] = useState<TimelineViewTab>('timeline');

  const {
    filters,
    setFilters,
    resetFilters,
    sortOrder,
    setSortOrder,
    orderedRecords,
    selectedRecord,
    setSelectedRecordId,
    timelineQuery,
    comparisonQuery,
    previousReportId,
    setPreviousReportId,
    latestReportId,
    setLatestReportId,
  } = useHealthTimeline();

  return (
    <div className="space-y-6">
      <PageHeader
        title="Chronological Health Timeline"
        subtitle="Inspect verified and pending health records over time, filter by date or type, and compare reports side by side."
        actions={
          <Link
            to="/health/copilot"
            className="inline-flex items-center gap-2 rounded-lg bg-teal-600 px-3.5 py-2 text-sm font-medium text-white hover:bg-teal-700"
          >
            <BotMessageSquare className="h-4 w-4" aria-hidden="true" />
            Ask Copilot
          </Link>
        }
      />

      <DemoDataBanner />

      {/* View Switcher */}
      <div
        role="tablist"
        aria-label="Timeline view modes"
        className="inline-flex rounded-lg border border-slate-200 bg-white p-1"
      >
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'timeline'}
          onClick={() => setActiveTab('timeline')}
          className={`inline-flex items-center gap-2 rounded-md px-3.5 py-1.5 text-sm font-medium transition-colors ${
            activeTab === 'timeline'
              ? 'bg-teal-600 text-white'
              : 'text-slate-600 hover:text-slate-900'
          }`}
        >
          <ListFilter className="h-4 w-4" aria-hidden="true" />
          Timeline Records
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'compare'}
          onClick={() => setActiveTab('compare')}
          className={`inline-flex items-center gap-2 rounded-md px-3.5 py-1.5 text-sm font-medium transition-colors ${
            activeTab === 'compare'
              ? 'bg-teal-600 text-white'
              : 'text-slate-600 hover:text-slate-900'
          }`}
        >
          <GitCompare className="h-4 w-4" aria-hidden="true" />
          Compare Reports
        </button>
      </div>

      {activeTab === 'compare' ? (
        comparisonQuery.isLoading ? (
          <LoadingState label="Loading report comparison..." />
        ) : comparisonQuery.isError ? (
          <ErrorState
            message={
              comparisonQuery.error instanceof Error
                ? comparisonQuery.error.message
                : 'Failed to load report comparison.'
            }
            onRetry={() => comparisonQuery.refetch()}
          />
        ) : (
          <ReportComparisonCard
            comparison={comparisonQuery.data}
            availableReports={orderedRecords}
            selectedPreviousId={previousReportId}
            selectedLatestId={latestReportId}
            onSelectPrevious={setPreviousReportId}
            onSelectLatest={setLatestReportId}
          />
        )
      ) : (
        <>
          <TimelineFilters
            filters={filters}
            sortOrder={sortOrder}
            onChangeFilters={setFilters}
            onChangeSortOrder={setSortOrder}
            onReset={resetFilters}
          />

          {timelineQuery.isLoading ? (
            <LoadingState label="Loading health timeline..." />
          ) : timelineQuery.isError ? (
            <ErrorState
              message={
                timelineQuery.error instanceof Error
                  ? timelineQuery.error.message
                  : 'Unable to load timeline records.'
              }
              onRetry={() => timelineQuery.refetch()}
            />
          ) : orderedRecords.length === 0 ? (
            <EmptyState
              title="No matching health records"
              description="Try clearing one or more filters or broadening your date range."
              action={
                <button
                  type="button"
                  onClick={resetFilters}
                  className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
                >
                  Reset all filters
                </button>
              }
            />
          ) : (
            <div className="grid gap-6 lg:grid-cols-12">
              <div className="lg:col-span-7">
                <div className="relative space-y-4 before:absolute before:top-4 before:bottom-4 before:left-2.5 before:w-px before:bg-slate-200">
                  {orderedRecords.map((record) => (
                    <TimelineRecordCard
                      key={record.id}
                      record={record}
                      isSelected={selectedRecord?.id === record.id}
                      onSelect={setSelectedRecordId}
                    />
                  ))}
                </div>
              </div>

              <div className="lg:col-span-5">
                <RecordDetailPanel record={selectedRecord} />
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
