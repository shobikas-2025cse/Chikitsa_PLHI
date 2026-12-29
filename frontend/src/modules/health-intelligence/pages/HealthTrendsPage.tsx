import { FormEvent, useEffect, useState } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  Info,
  LineChart as LineChartIcon,
  RotateCcw,
  Search,
} from 'lucide-react';
import {
  AuthRequiredState,
  Card,
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
} from '../../../components';
import { useDocumentTitle } from '../../../hooks/useDocumentTitle';
import {
  formatProfileDemographics,
  useActiveProfile,
} from '../context/ActiveProfileContext';
import { HealthTrendChart } from '../components/HealthTrendChart';
import {
  useAvailableTrendTestNames,
  useHealthTrends,
} from '../hooks/useHealthTrends';
import {
  extractApiErrorMessage,
  isUnauthenticatedError,
} from '../services/healthIntelligenceService';

const TREND_PAGE_SIZE = 50;

export function HealthTrendsPage() {
  useDocumentTitle('Health Trends');
  const { activeProfileId, activeProfile } = useActiveProfile();
  const { reportsQuery, testNames } = useAvailableTrendTestNames(
    activeProfileId || undefined
  );

  const [testNameInput, setTestNameInput] = useState('');
  const [startDateInput, setStartDateInput] = useState('');
  const [endDateInput, setEndDateInput] = useState('');
  const [validationError, setValidationError] = useState('');
  const [activeQueryParams, setActiveQueryParams] = useState<{
    test_name: string;
    start_date?: string;
    end_date?: string;
    limit: number;
    offset: number;
    profile_id?: string;
  } | null>(null);

  // Reset and auto-select first available test name when active family profile switches
  useEffect(() => {
    setTestNameInput('');
    setActiveQueryParams(null);
  }, [activeProfileId]);

  // Auto-select the first available test name once verified records load
  useEffect(() => {
    if (!testNameInput && testNames.length > 0 && !activeQueryParams) {
      const initialTest = testNames[0];
      setTestNameInput(initialTest);
      setActiveQueryParams({
        test_name: initialTest,
        limit: TREND_PAGE_SIZE,
        offset: 0,
        profile_id: activeProfileId || undefined,
      });
    }
  }, [testNames, testNameInput, activeQueryParams, activeProfileId]);

  const trendsQuery = useHealthTrends(activeQueryParams);

  const applyFilters = (nextTestName = testNameInput) => {
    const trimmedName = nextTestName.trim();
    if (!trimmedName) {
      setValidationError('Select or enter a test name to view trends.');
      return;
    }
    if (startDateInput && endDateInput && startDateInput > endDateInput) {
      setValidationError('From date must be on or before Through date.');
      return;
    }
    setValidationError('');
    setActiveQueryParams({
      test_name: trimmedName,
      start_date: startDateInput || undefined,
      end_date: endDateInput || undefined,
      limit: TREND_PAGE_SIZE,
      offset: 0,
      profile_id: activeProfileId || undefined,
    });
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    applyFilters();
  };

  const handleReset = () => {
    const fallbackName = testNames[0] ?? '';
    setTestNameInput(fallbackName);
    setStartDateInput('');
    setEndDateInput('');
    setValidationError('');
    setActiveQueryParams(
      fallbackName
        ? {
            test_name: fallbackName,
            limit: TREND_PAGE_SIZE,
            offset: 0,
            profile_id: activeProfileId || undefined,
          }
        : null
    );
  };

  const trendsData = trendsQuery.data;
  const pageCount = trendsData
    ? Math.max(1, Math.ceil(trendsData.pagination.total / trendsData.pagination.limit))
    : 1;
  const currentPage = trendsData
    ? Math.floor(trendsData.pagination.offset / trendsData.pagination.limit)
    : 0;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Health Trends"
        subtitle={
          activeProfile
            ? `Chronological numeric readings for ${activeProfile.full_name} (${formatProfileDemographics(activeProfile)}), separated by unit without conversion.`
            : 'Chronological numeric readings from verified records, separated by unit without conversion.'
        }
      />

      {/* Test & Date Filter Controls */}
      <Card>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid gap-4 md:grid-cols-4">
            {testNames.length > 0 ? (
              <div>
                <label
                  htmlFor="trend-test-select"
                  className="mb-1.5 block text-xs font-semibold text-[#283A35]"
                >
                  Select recorded test
                </label>
                <select
                  id="trend-test-select"
                  value={testNames.includes(testNameInput) ? testNameInput : ''}
                  onChange={(e) => {
                    const chosen = e.target.value;
                    setTestNameInput(chosen);
                    if (chosen) applyFilters(chosen);
                  }}
                  className="w-full rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] px-3 py-2 text-sm text-[#283A35] focus:border-[#3F806F] focus:outline-none focus:ring-2 focus:ring-[#3F806F]/20"
                >
                  <option value="">Choose from verified tests...</option>
                  {testNames.map((name) => (
                    <option key={name} value={name}>
                      {name}
                    </option>
                  ))}
                </select>
              </div>
            ) : null}

            <div className={testNames.length > 0 ? '' : 'md:col-span-2'}>
              <label
                htmlFor="trend-test-input"
                className="mb-1.5 block text-xs font-semibold text-[#283A35]"
              >
                Exact test name
              </label>
              <input
                id="trend-test-input"
                type="text"
                value={testNameInput}
                onChange={(e) => setTestNameInput(e.target.value)}
                placeholder="e.g. Glucose"
                className="w-full rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] px-3 py-2 text-sm text-[#283A35] placeholder:text-[#78847E] focus:border-[#3F806F] focus:outline-none focus:ring-2 focus:ring-[#3F806F]/20"
              />
            </div>

            <div>
              <label
                htmlFor="trend-start-date"
                className="mb-1.5 block text-xs font-semibold text-[#283A35]"
              >
                From date
              </label>
              <input
                id="trend-start-date"
                type="date"
                value={startDateInput}
                onChange={(e) => setStartDateInput(e.target.value)}
                className="w-full rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] px-3 py-2 text-sm text-[#283A35] focus:border-[#3F806F] focus:outline-none focus:ring-2 focus:ring-[#3F806F]/20"
              />
            </div>

            <div>
              <label
                htmlFor="trend-end-date"
                className="mb-1.5 block text-xs font-semibold text-[#283A35]"
              >
                Through date
              </label>
              <input
                id="trend-end-date"
                type="date"
                value={endDateInput}
                onChange={(e) => setEndDateInput(e.target.value)}
                className="w-full rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] px-3 py-2 text-sm text-[#283A35] focus:border-[#3F806F] focus:outline-none focus:ring-2 focus:ring-[#3F806F]/20"
              />
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <button
              type="submit"
              className="inline-flex items-center gap-2 rounded-lg bg-[#3F806F] px-4 py-2 text-sm font-semibold text-white hover:bg-[#356c5e]"
            >
              <Search className="h-4 w-4" aria-hidden="true" />
              Load Trends
            </button>
            <button
              type="button"
              onClick={handleReset}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] px-3.5 py-2 text-sm font-medium text-[#283A35] hover:bg-[#E5EEE7]"
            >
              <RotateCcw className="h-4 w-4 text-[#78847E]" aria-hidden="true" />
              Reset
            </button>
            {validationError ? (
              <p role="alert" className="text-sm text-rose-700">
                {validationError}
              </p>
            ) : null}
          </div>
        </form>
      </Card>

      {/* Main Content States */}
      {reportsQuery.isError && isUnauthenticatedError(reportsQuery.error) ? (
        <AuthRequiredState
          featureName="health trends"
          onRetry={() => reportsQuery.refetch()}
        />
      ) : trendsQuery.isLoading ? (
        <LoadingState label="Loading historical numeric readings..." />
      ) : trendsQuery.isError ? (
        isUnauthenticatedError(trendsQuery.error) ? (
          <AuthRequiredState
            featureName="health trends"
            onRetry={() => trendsQuery.refetch()}
          />
        ) : (
          <ErrorState
            message={extractApiErrorMessage(
              trendsQuery.error,
              'Failed to load health trend readings.'
            )}
            onRetry={() => trendsQuery.refetch()}
          />
        )
      ) : !activeQueryParams ? (
        <EmptyState
          icon={<LineChartIcon className="h-5 w-5" aria-hidden="true" />}
          title="Select a test name to view trends"
          description="Choose a verified test name or enter an exact test name above to inspect historical numeric readings."
        />
      ) : trendsData ? (
        <div className="space-y-5">
          {trendsData.message ? (
            <div
              role="status"
              className="flex items-start gap-2.5 rounded-xl border border-[#D4E4DC] bg-[#E5EEE7] px-4 py-3 text-sm text-[#283A35]"
            >
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#3F806F]" aria-hidden="true" />
              <span>{trendsData.message}</span>
            </div>
          ) : null}

          {trendsData.unit_series.length === 0 ? (
            <EmptyState
              icon={<LineChartIcon className="h-5 w-5" aria-hidden="true" />}
              title={`No verified readings for "${trendsData.test_name}"`}
              description="No verified numeric readings matched this exact test name and date range."
            />
          ) : (
            <>
              <div className="space-y-5">
                {trendsData.unit_series.map((series, idx) => (
                  <HealthTrendChart
                    key={`${series.unit ?? 'none'}-${idx}`}
                    testName={trendsData.test_name}
                    unitSeries={series}
                  />
                ))}
              </div>

              {trendsData.pagination.total > trendsData.pagination.limit ? (
                <nav
                  aria-label="Trend reading pages"
                  className="flex items-center justify-between rounded-xl border border-[#E5E9E5] bg-[#FFFFFF] px-4 py-3"
                >
                  <button
                    type="button"
                    disabled={currentPage === 0}
                    onClick={() =>
                      setActiveQueryParams((prev) =>
                        prev
                          ? {
                              ...prev,
                              offset: Math.max(
                                0,
                                (currentPage - 1) * prev.limit
                              ),
                            }
                          : prev
                      )
                    }
                    className="inline-flex items-center gap-1 rounded-lg px-3 py-2 text-sm font-medium text-[#283A35] hover:bg-[#E5EEE7] disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    <ChevronLeft className="h-4 w-4" aria-hidden="true" />
                    Previous
                  </button>
                  <span className="text-xs font-medium text-[#78847E]">
                    Page {currentPage + 1} of {pageCount} (
                    {trendsData.pagination.total} total readings)
                  </span>
                  <button
                    type="button"
                    disabled={!trendsData.pagination.has_more}
                    onClick={() =>
                      setActiveQueryParams((prev) =>
                        prev
                          ? {
                              ...prev,
                              offset: (currentPage + 1) * prev.limit,
                            }
                          : prev
                      )
                    }
                    className="inline-flex items-center gap-1 rounded-lg px-3 py-2 text-sm font-medium text-[#283A35] hover:bg-[#E5EEE7] disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    Next
                    <ChevronRight className="h-4 w-4" aria-hidden="true" />
                  </button>
                </nav>
              ) : null}
            </>
          )}
        </div>
      ) : null}
    </div>
  );
}
