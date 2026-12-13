import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { CalendarClock } from 'lucide-react';
import {
  AuthRequiredState,
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
} from '../../../components';
import { useDocumentTitle } from '../../../hooks/useDocumentTitle';
import { ReportComparisonFeature } from '../components/ReportComparisonFeature';
import { PrescriptionComparisonFeature } from '../components/PrescriptionComparisonFeature';
import { fetchConfirmedPrescriptions } from '../services/prescriptionComparison';
import {
  extractApiErrorMessage,
  fetchVerifiedTimelineReports,
  isUnauthenticatedError,
} from '../services/healthIntelligenceService';

export function HealthComparisonPage() {
  useDocumentTitle('Report Comparison');

  const reportsQuery = useQuery({
    queryKey: ['health-intelligence', 'verified-timeline-reports'],
    queryFn: fetchVerifiedTimelineReports,
  });
  const prescriptionsQuery = useQuery({
    queryKey: ['health-intelligence', 'confirmed-prescriptions'],
    queryFn: fetchConfirmedPrescriptions,
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Report Comparison"
        subtitle="Compare matching measurements, incompatible units, and unmatched tests between two verified reports."
        actions={
          <Link
            to="/health/timeline"
            className="inline-flex items-center gap-2 rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] px-3.5 py-2 text-sm font-medium text-[#283A35] hover:bg-[#E5EEE7]"
          >
            <CalendarClock className="h-4 w-4 text-[#3F806F]" aria-hidden="true" />
            Health Timeline
          </Link>
        }
      />

      {reportsQuery.isLoading ? (
        <LoadingState label="Loading verified reports for comparison..." />
      ) : reportsQuery.isError ? (
        isUnauthenticatedError(reportsQuery.error) ? (
          <AuthRequiredState
            featureName="report comparisons"
            onRetry={() => reportsQuery.refetch()}
          />
        ) : (
          <ErrorState
            message={extractApiErrorMessage(
              reportsQuery.error,
              'Unable to load verified reports.'
            )}
            onRetry={() => reportsQuery.refetch()}
          />
        )
      ) : !reportsQuery.data || reportsQuery.data.length === 0 ? (
        <EmptyState
          title="No verified reports available"
          description="Verified medical reports will appear here for side-by-side comparison once available."
        />
      ) : (
        <ReportComparisonFeature reports={reportsQuery.data} />
      )}
      {prescriptionsQuery.isLoading ? (
        <p role="status" className="text-sm text-[#78847E]">Loading confirmed prescriptions…</p>
      ) : prescriptionsQuery.isError ? (
        <p role="alert" className="text-sm text-red-700">Could not load confirmed prescriptions for comparison.</p>
      ) : (
        <PrescriptionComparisonFeature prescriptions={prescriptionsQuery.data ?? []} />
      )}
    </div>
  );
}
