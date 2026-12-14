import { useQuery } from '@tanstack/react-query';
import { fetchDashboardSummary } from '../services/healthIntelligenceService';

export function useHealthDashboard(recentLimit = 10, profileId?: string) {
  return useQuery({
    queryKey: ['health-intelligence', 'dashboard-summary', recentLimit, profileId ?? 'all'],
    queryFn: () => fetchDashboardSummary(recentLimit, profileId),
  });
}
