import { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  fetchReportComparison,
  fetchTimelineRecords,
} from '../services/healthIntelligenceService';
import type { HealthRecord, TimelineFiltersState } from '../types/health.types';

const DEFAULT_FILTERS: TimelineFiltersState = {
  search: '',
  recordType: 'all',
  startDate: '',
  endDate: '',
  onlyVerified: false,
};

export function useHealthTimeline() {
  const [filters, setFilters] = useState<TimelineFiltersState>(DEFAULT_FILTERS);
  const [sortOrder, setSortOrder] = useState<'desc' | 'asc'>('desc');
  const [selectedRecordId, setSelectedRecordId] = useState<string | null>(null);
  const [previousReportId, setPreviousReportId] = useState<string>('');
  const [latestReportId, setLatestReportId] = useState<string>('');

  const timelineQuery = useQuery({
    queryKey: ['health-intelligence', 'timeline', filters],
    queryFn: () => fetchTimelineRecords(filters),
  });

  const comparisonQuery = useQuery({
    queryKey: [
      'health-intelligence',
      'timeline-comparison',
      previousReportId || 'default-prev',
      latestReportId || 'default-latest',
    ],
    queryFn: () =>
      fetchReportComparison(
        previousReportId || undefined,
        latestReportId || undefined
      ),
  });

  const orderedRecords: HealthRecord[] = useMemo(() => {
    const records = timelineQuery.data ?? [];
    if (sortOrder === 'desc') return records;
    return [...records].sort((a, b) =>
      a.recordDate.localeCompare(b.recordDate)
    );
  }, [timelineQuery.data, sortOrder]);

  const selectedRecord = useMemo(
    () =>
      orderedRecords.find((record) => record.id === selectedRecordId) ??
      orderedRecords[0] ??
      null,
    [orderedRecords, selectedRecordId]
  );

  const resetFilters = () => {
    setFilters(DEFAULT_FILTERS);
  };

  return {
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
  };
}
