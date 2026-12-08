import { useQuery } from '@tanstack/react-query';
import {
  fetchConfirmedHealthRecords,
  fetchReportComparison,
} from '../services/healthIntelligenceService';

export function useHealthDashboard() {
  const overviewQuery = useQuery({
    queryKey: ['health-intelligence', 'dashboard-overview'],
    queryFn: fetchConfirmedHealthRecords,
  });

  const comparisonQuery = useQuery({
    queryKey: ['health-intelligence', 'default-report-comparison'],
    queryFn: () => fetchReportComparison(),
  });

  return {
    overviewQuery,
    comparisonQuery,
  };
}
