import { useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  fetchHealthTrends,
  fetchVerifiedTimelineReports,
  type FetchHealthTrendsParams,
} from '../services/healthIntelligenceService';

export function useAvailableTrendTestNames(profileId?: string) {
  const reportsQuery = useQuery({
    queryKey: ['health-intelligence', 'verified-timeline-reports', profileId ?? 'all'],
    queryFn: () => fetchVerifiedTimelineReports(profileId),
  });

  const testNames = useMemo(() => {
    const names = new Set<string>();
    for (const report of reportsQuery.data ?? []) {
      for (const record of report.results) {
        const name = record.test_name?.trim();
        if (name) names.add(name);
      }
    }
    return [...names].sort((a, b) => a.localeCompare(b));
  }, [reportsQuery.data]);

  return { reportsQuery, testNames };
}

export function useHealthTrends(params: FetchHealthTrendsParams | null) {
  return useQuery({
    queryKey: ['health-intelligence', 'trends', params],
    queryFn: () => fetchHealthTrends(params!),
    enabled: Boolean(params?.test_name.trim()),
  });
}
