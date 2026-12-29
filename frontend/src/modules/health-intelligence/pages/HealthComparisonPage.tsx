import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { AlertCircle, CalendarClock, FolderOpen } from 'lucide-react';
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
import { ReportComparisonFeature } from '../components/ReportComparisonFeature';
import { PrescriptionComparisonFeature } from '../components/PrescriptionComparisonFeature';
import { listMedicalDocuments } from '../services/documentService';
import { HEALTH_INTELLIGENCE_QUERY_KEY } from '../services/documentWorkflow';
import { fetchConfirmedPrescriptions } from '../services/prescriptionComparison';
import {
  extractApiErrorMessage,
  fetchVerifiedTimelineReports,
  isUnauthenticatedError,
} from '../services/healthIntelligenceService';

export function HealthComparisonPage() {
  useDocumentTitle('Report Comparison');
  const { activeProfileId, activeProfile } = useActiveProfile();

  const reportsQuery = useQuery({
    queryKey: ['health-intelligence', 'verified-timeline-reports', activeProfileId || 'all'],
    queryFn: () => fetchVerifiedTimelineReports(activeProfileId || undefined),
  });
  const documentsQuery = useQuery({
    queryKey: [...HEALTH_INTELLIGENCE_QUERY_KEY, 'documents', activeProfileId || 'all'],
    queryFn: () => listMedicalDocuments(activeProfileId || undefined),
  });
  const prescriptionsQuery = useQuery({
    queryKey: ['health-intelligence', 'confirmed-prescriptions', activeProfileId || 'all'],
    queryFn: () => fetchConfirmedPrescriptions(activeProfileId || undefined),
  });

  const unreadyLabDocuments = (documentsQuery.data?.documents ?? []).filter(
    (doc) => {
      const normalizedType = doc.document_type.trim().toLowerCase();
      return (
        (normalizedType === 'lab' || normalizedType === 'lab_report') &&
        !doc.comparison_eligible
      );
    }
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Report Comparison"
        subtitle={
          activeProfile
            ? `Longitudinal parameter-wise report comparison for ${activeProfile.full_name} (${formatProfileDemographics(activeProfile)}).`
            : 'Compare matching measurements across verified laboratory reports without charts or clinical guesses.'
        }
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Link
              to="/health/documents"
              className="inline-flex items-center gap-2 rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] px-3.5 py-2 text-sm font-medium text-[#283A35] hover:bg-[#E5EEE7]"
            >
              <FolderOpen className="h-4 w-4 text-[#3F806F]" aria-hidden="true" />
              Document Library
            </Link>
            <Link
              to="/health/timeline"
              className="inline-flex items-center gap-2 rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] px-3.5 py-2 text-sm font-medium text-[#283A35] hover:bg-[#E5EEE7]"
            >
              <CalendarClock className="h-4 w-4 text-[#3F806F]" aria-hidden="true" />
              Health Timeline
            </Link>
          </div>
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
          description="At least two confirmed laboratory reports with report dates are required before you can compare results."
        />
      ) : (
        <ReportComparisonFeature reports={reportsQuery.data} />
      )}

      {unreadyLabDocuments.length > 0 ? (
        <Card className="space-y-3 border-amber-200 bg-amber-50/50">
          <div className="flex items-start gap-2">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" aria-hidden="true" />
            <div>
              <h2 className="text-sm font-semibold text-[#283A35]">
                Uploaded laboratory reports not yet eligible for comparison ({unreadyLabDocuments.length})
              </h2>
              <p className="text-xs text-[#52645C]">
                Only confirmed laboratory reports with verified records and a report date appear in the comparison selectors above.
              </p>
            </div>
          </div>
          <ul className="divide-y divide-[#E5E9E5] rounded-lg border border-[#E5E9E5] bg-white">
            {unreadyLabDocuments.map((doc) => (
              <li
                key={doc.id}
                className="flex flex-col gap-2 px-4 py-3 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="truncate text-sm font-medium text-[#283A35]">
                      {doc.display_name}
                    </span>
                    <span className="rounded-full border border-amber-200 bg-amber-50 px-2.5 py-0.5 text-[11px] font-semibold text-amber-900">
                      {doc.lifecycle_stage}
                    </span>
                  </div>
                  <p className="mt-0.5 text-xs text-[#52645C]">
                    Original file: {doc.file_name}
                  </p>
                  <p className="mt-0.5 text-xs text-[#78847E]">
                    {doc.comparison_ineligible_reason || 'Needs review before comparison.'}
                  </p>
                </div>
                <Link
                  to={
                    doc.can_resume_review || doc.can_retry_extraction
                      ? `/health/documents/new?documentId=${encodeURIComponent(doc.id)}`
                      : '/health/documents'
                  }
                  className="inline-flex shrink-0 items-center justify-center rounded-lg border border-[#3F806F] px-3 py-1.5 text-xs font-semibold text-[#3F806F] hover:bg-[#E5EEE7]"
                >
                  {doc.can_resume_review
                    ? 'Review & confirm'
                    : doc.can_retry_extraction
                      ? 'Retry extraction'
                      : 'Manage in library'}
                </Link>
              </li>
            ))}
          </ul>
        </Card>
      ) : null}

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
