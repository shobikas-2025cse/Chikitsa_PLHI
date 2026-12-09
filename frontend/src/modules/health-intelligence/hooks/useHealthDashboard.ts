import { useQuery } from '@tanstack/react-query';
import { fetchDashboardSummary } from '../services/healthIntelligenceService';

export function useHealthDashboard(recentLimit = 10) {
  return useQuery({
    queryKey: ['health-intelligence', 'dashboard-summary', recentLimit],
    queryFn: () => fetchDashboardSummary(recentLimit),
  });
}
