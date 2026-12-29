import { useEffect, useMemo, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  CheckCircle2,
  Eye,
  FileCheck2,
  FileUp,
  FolderOpen,
  LoaderCircle,
  Pencil,
  RefreshCw,
  RotateCcw,
  Wrench,
} from 'lucide-react';
import { useAuth } from '../../../auth';
import {
  AuthRequiredState,
  Card,
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
} from '../../../components';
import { useDocumentTitle } from '../../../hooks/useDocumentTitle';
import { useActiveProfile } from '../context/ActiveProfileContext';
import { DocumentPreviewModal } from '../components/DocumentPreviewModal';
import { formatDateTime, formatReportDate } from '../components/recordDisplayUtils';
import {
  listMedicalDocuments,
  recoverMedicalDocument,
  updateMedicalDocumentDisplayName,
} from '../services/documentService';
import {
  HEALTH_INTELLIGENCE_QUERY_KEY,
  refreshHealthIntelligence,
} from '../services/documentWorkflow';
import { documentWorkflow } from '../services/documentService';
import {
  extractApiErrorMessage,
  isUnauthenticatedError,
} from '../services/healthIntelligenceService';
import { listOwnedHealthProfiles } from '../services/healthProfiles';
import type {
  DocumentConfirmationStatus,
  DocumentLifecycleSummary,
} from '../types/health.types';

const STATUS_BADGE_CLASSES: Record<DocumentConfirmationStatus, string> = {
  confirmed: 'border-[#D4E4DC] bg-[#E5EEE7] text-[#283A35]',
  pending_confirmation: 'border-amber-200 bg-amber-50 text-amber-900',
  pending_extraction: 'border-sky-200 bg-sky-50 text-sky-900',
  rejected: 'border-red-200 bg-red-50 text-red-800',
  failed: 'border-red-200 bg-red-50 text-red-800',
};

function formatDocumentType(type: string): string {
  const normalized = type.trim().toLowerCase();
  if (normalized === 'prescription') return 'Prescription';
  if (normalized === 'lab_report' || normalized === 'lab') return 'Lab report';
  return type || 'Unknown';
}

export function DocumentLibraryPage() {
  useDocumentTitle('Medical Document Library');
  const { user } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { activeProfileId } = useActiveProfile();

  const [selectedProfileId, setSelectedProfileId] = useState(activeProfileId || '');
  useEffect(() => {
    setSelectedProfileId(activeProfileId || '');
  }, [activeProfileId]);
  const [typeFilter, setTypeFilter] = useState<'all' | 'lab' | 'prescription'>('all');
  const [statusFilter, setStatusFilter] = useState<'all' | DocumentConfirmationStatus>('all');
  const [previewDoc, setPreviewDoc] = useState<DocumentLifecycleSummary | null>(null);
  const [editingDocId, setEditingDocId] = useState<string | null>(null);
  const [editingName, setEditingName] = useState('');
  const [busyDocId, setBusyDocId] = useState<string | null>(null);
  const [actionMessage, setActionMessage] = useState('');
  const [actionError, setActionError] = useState('');

  const profilesQuery = useQuery({
    queryKey: [...HEALTH_INTELLIGENCE_QUERY_KEY, 'profiles', user?.id],
    queryFn: () => listOwnedHealthProfiles(user!.id),
    enabled: Boolean(user?.id),
  });

  const documentsQuery = useQuery({
    queryKey: [...HEALTH_INTELLIGENCE_QUERY_KEY, 'documents', selectedProfileId || 'all'],
    queryFn: () => listMedicalDocuments(selectedProfileId || undefined),
  });

  const profiles = profilesQuery.data ?? [];
  const documents = useMemo(
    () => documentsQuery.data?.documents ?? [],
    [documentsQuery.data]
  );

  const filteredDocuments = useMemo(() => {
    return documents.filter((doc) => {
      const normalizedType = doc.document_type.trim().toLowerCase();
      if (
        typeFilter === 'lab' &&
        normalizedType !== 'lab' &&
        normalizedType !== 'lab_report'
      ) {
        return false;
      }
      if (typeFilter === 'prescription' && normalizedType !== 'prescription') {
        return false;
      }
      if (statusFilter !== 'all' && doc.confirmation_status !== statusFilter) {
        return false;
      }
      return true;
    });
  }, [documents, statusFilter, typeFilter]);

  const statusCounts = documentsQuery.data?.status_counts ?? {};

  const handleRetryExtraction = async (doc: DocumentLifecycleSummary) => {
    setBusyDocId(doc.id);
    setActionError('');
    setActionMessage('');
    try {
      const result = await documentWorkflow.retryExtraction(doc.id);
      await refreshHealthIntelligence(queryClient);
      if (result.extraction_status === 'pending_confirmation') {
        setActionMessage(
          `Extraction completed for "${doc.file_name}". Opening review.`
        );
        navigate(`/health/documents/new?documentId=${encodeURIComponent(doc.id)}`);
      } else {
        setActionMessage(
          `Extraction is still pending for "${doc.file_name}". Your original file remains safely stored.`
        );
      }
    } catch (error) {
      setActionError(
        extractApiErrorMessage(
          error,
          `Could not retry extraction for "${doc.file_name}".`
        )
      );
    } finally {
      setBusyDocId(null);
    }
  };

  const handleRecover = async (doc: DocumentLifecycleSummary) => {
    setBusyDocId(doc.id);
    setActionError('');
    setActionMessage('');
    try {
      const result = await recoverMedicalDocument(doc.id);
      await refreshHealthIntelligence(queryClient);
      setActionMessage(
        result.actions_taken.length > 0
          ? result.actions_taken.join(' ')
          : `Checked "${doc.display_name}": status is ${result.document.lifecycle_stage}.`
      );
    } catch (error) {
      setActionError(
        extractApiErrorMessage(error, `Could not recover "${doc.display_name}".`)
      );
    } finally {
      setBusyDocId(null);
    }
  };

  const handleSaveDisplayName = async (doc: DocumentLifecycleSummary) => {
    const trimmed = editingName.trim();
    if (!trimmed) {
      setActionError('Record display name cannot be empty.');
      return;
    }
    setBusyDocId(doc.id);
    setActionError('');
    setActionMessage('');
    try {
      const updated = await updateMedicalDocumentDisplayName(doc.id, trimmed);
      await refreshHealthIntelligence(queryClient);
      setEditingDocId(null);
      setEditingName('');
      setActionMessage(
        `Updated record name to "${updated.display_name}" (original file "${updated.file_name}" preserved).`
      );
    } catch (error) {
      setActionError(
        extractApiErrorMessage(
          error,
          `Could not update record name for "${doc.file_name}".`
        )
      );
    } finally {
      setBusyDocId(null);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Medical Document Library"
        subtitle="Access uploaded PDFs and images, inspect extraction and confirmation statuses, and continue pending reviews."
        actions={
          <>
            <button
              type="button"
              onClick={() => void documentsQuery.refetch()}
              disabled={documentsQuery.isFetching}
              className="inline-flex items-center gap-2 rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] px-3.5 py-2 text-sm font-medium text-[#283A35] hover:bg-[#E5EEE7] disabled:opacity-50"
            >
              <RefreshCw
                className={`h-4 w-4 text-[#3F806F] ${documentsQuery.isFetching ? 'animate-spin' : ''}`}
                aria-hidden="true"
              />
              Refresh
            </button>
            <Link
              to="/health/documents/new"
              className="inline-flex items-center gap-2 rounded-lg bg-[#3F806F] px-3.5 py-2 text-sm font-medium text-white hover:bg-[#356c5e]"
            >
              <FileUp className="h-4 w-4" aria-hidden="true" />
              Upload Document
            </Link>
          </>
        }
      />

      {actionError ? (
        <div
          role="alert"
          className="flex gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800"
        >
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{actionError}</span>
        </div>
      ) : null}

      {actionMessage ? (
        <div
          role="status"
          className="flex gap-2 rounded-lg border border-[#D4E4DC] bg-[#E5EEE7] p-3 text-sm text-[#283A35]"
        >
          <CheckCircle2 className="h-4 w-4 shrink-0 text-[#3F806F]" />
          <span>{actionMessage}</span>
        </div>
      ) : null}

      <Card className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-3">
          <label className="block text-xs font-semibold text-[#52645C]">
            Health profile
            <select
              value={selectedProfileId}
              onChange={(event) => setSelectedProfileId(event.target.value)}
              className="mt-1 w-full rounded-lg border border-[#D8E0DA] bg-white px-3 py-2 text-sm text-[#283A35]"
            >
              <option value="">All owned profiles</option>
              {profiles.map((profile) => (
                <option key={profile.id} value={profile.id}>
                  {profile.full_name}
                </option>
              ))}
            </select>
          </label>

          <label className="block text-xs font-semibold text-[#52645C]">
            Document type
            <select
              value={typeFilter}
              onChange={(event) =>
                setTypeFilter(event.target.value as 'all' | 'lab' | 'prescription')
              }
              className="mt-1 w-full rounded-lg border border-[#D8E0DA] bg-white px-3 py-2 text-sm text-[#283A35]"
            >
              <option value="all">All document types</option>
              <option value="lab">Lab reports</option>
              <option value="prescription">Prescriptions</option>
            </select>
          </label>

          <label className="block text-xs font-semibold text-[#52645C]">
            Confirmation status
            <select
              value={statusFilter}
              onChange={(event) =>
                setStatusFilter(
                  event.target.value as 'all' | DocumentConfirmationStatus
                )
              }
              className="mt-1 w-full rounded-lg border border-[#D8E0DA] bg-white px-3 py-2 text-sm text-[#283A35]"
            >
              <option value="all">All statuses</option>
              <option value="confirmed">Confirmed</option>
              <option value="pending_confirmation">Pending confirmation</option>
              <option value="pending_extraction">Uploaded / Pending extraction</option>
              <option value="failed">Failed / Incomplete</option>
              <option value="rejected">Rejected</option>
            </select>
          </label>
        </div>

        <div className="flex flex-wrap gap-2 text-xs">
          <span className="rounded-full border border-[#E5E9E5] bg-[#F7F8F4] px-3 py-1 font-medium text-[#283A35]">
            Total: {documents.length}
          </span>
          <span className="rounded-full border border-[#D4E4DC] bg-[#E5EEE7] px-3 py-1 font-medium text-[#283A35]">
            Confirmed: {statusCounts.confirmed ?? 0}
          </span>
          <span className="rounded-full border border-amber-200 bg-amber-50 px-3 py-1 font-medium text-amber-900">
            Pending confirmation: {statusCounts.pending_confirmation ?? 0}
          </span>
          <span className="rounded-full border border-sky-200 bg-sky-50 px-3 py-1 font-medium text-sky-900">
            Uploaded / Pending extraction: {statusCounts.pending_extraction ?? 0}
          </span>
          {(statusCounts.failed ?? 0) > 0 ? (
            <span className="rounded-full border border-red-200 bg-red-50 px-3 py-1 font-medium text-red-800">
              Failed: {statusCounts.failed}
            </span>
          ) : null}
        </div>
      </Card>

      {documentsQuery.isLoading ? (
        <LoadingState label="Loading your uploaded medical documents..." />
      ) : documentsQuery.isError ? (
        isUnauthenticatedError(documentsQuery.error) ? (
          <AuthRequiredState
            featureName="your medical document library"
            onRetry={() => documentsQuery.refetch()}
          />
        ) : (
          <ErrorState
            message={extractApiErrorMessage(
              documentsQuery.error,
              'Could not load your uploaded medical documents.'
            )}
            onRetry={() => documentsQuery.refetch()}
          />
        )
      ) : filteredDocuments.length === 0 ? (
        <EmptyState
          title={
            documents.length === 0
              ? 'No medical documents uploaded yet'
              : 'No documents match your selected filters'
          }
          description={
            documents.length === 0
              ? 'Upload a PDF, JPG, JPEG, or PNG medical report or prescription to begin extraction and review.'
              : 'Adjust the profile, document type, or status filter to view your other uploaded documents.'
          }
          action={
            documents.length === 0 ? (
              <Link
                to="/health/documents/new"
                className="inline-flex items-center gap-2 rounded-lg bg-[#3F806F] px-4 py-2 text-sm font-semibold text-white hover:bg-[#356c5e]"
              >
                <FileUp className="h-4 w-4" aria-hidden="true" />
                Upload Medical Document
              </Link>
            ) : undefined
          }
        />
      ) : (
        <div className="space-y-4">
          {filteredDocuments.map((doc) => {
            const isBusy = busyDocId === doc.id;
            return (
              <Card key={doc.id} className="space-y-4">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div className="min-w-0 space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <FolderOpen
                        className="h-4 w-4 shrink-0 text-[#3F806F]"
                        aria-hidden="true"
                      />
                      <h2 className="break-words text-base font-semibold text-[#283A35]">
                        {doc.display_name}
                      </h2>
                      <span className="rounded-md border border-[#D4E4DC] bg-[#F7F8F4] px-2 py-0.5 text-xs font-semibold text-[#283A35]">
                        {doc.file_format}
                      </span>
                    </div>
                    <p className="break-all text-xs text-[#52645C]">
                      Original file: <span className="font-medium">{doc.file_name}</span>
                    </p>
                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-[#78847E]">
                      <span>Type: {formatDocumentType(doc.document_type)}</span>
                      {doc.profile_name ? (
                        <span>Profile: {doc.profile_name}</span>
                      ) : null}
                      <span>
                        Uploaded:{' '}
                        {doc.created_at
                          ? formatDateTime(doc.created_at)
                          : 'Date unavailable'}
                      </span>
                      <span>
                        Report date:{' '}
                        {doc.report_date
                          ? formatReportDate(doc.report_date)
                          : 'Not set'}
                      </span>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`rounded-full border px-3 py-1 text-xs font-semibold ${STATUS_BADGE_CLASSES[doc.confirmation_status]}`}
                    >
                      {doc.lifecycle_stage}
                    </span>
                  </div>
                </div>

                <div className="grid gap-2 rounded-lg border border-[#E5E9E5] bg-[#F7F8F4] p-3 text-xs sm:grid-cols-4">
                  <div>
                    <span className="text-[#78847E]">Processing status</span>
                    <p className="mt-0.5 font-semibold capitalize text-[#283A35]">
                      {doc.processing_status.replace('_', ' ')}
                    </p>
                  </div>
                  <div>
                    <span className="text-[#78847E]">Extraction status</span>
                    <p className="mt-0.5 font-semibold capitalize text-[#283A35]">
                      {doc.extraction_status.replace('_', ' ')}
                    </p>
                  </div>
                  <div>
                    <span className="text-[#78847E]">Confirmation status</span>
                    <p className="mt-0.5 font-semibold capitalize text-[#283A35]">
                      {doc.confirmation_status.replace('_', ' ')}
                    </p>
                  </div>
                  <div>
                    <span className="text-[#78847E]">Verified records</span>
                    <p className="mt-0.5 font-semibold text-[#283A35]">
                      {doc.verified_record_count}
                    </p>
                  </div>
                </div>

                {doc.comparison_ineligible_reason ? (
                  <p className="text-xs text-[#78847E]">
                    Comparison status: {doc.comparison_ineligible_reason}
                  </p>
                ) : (
                  <p className="text-xs text-[#3F806F]">
                    Ready for Report Comparison.
                  </p>
                )}

                {doc.recovery_needed && doc.recovery_reason ? (
                  <div className="rounded-lg border border-amber-200 bg-amber-50 p-2.5 text-xs text-amber-900">
                    {doc.recovery_reason}
                  </div>
                ) : null}

                <div className="flex flex-wrap items-center gap-2.5 border-t border-[#E5E9E5] pt-3">
                  {doc.has_original_file ? (
                    <button
                      type="button"
                      onClick={() => setPreviewDoc(doc)}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-[#D4E4DC] bg-[#FFFFFF] px-3 py-1.5 text-xs font-semibold text-[#283A35] hover:bg-[#E5EEE7]"
                    >
                      <Eye className="h-3.5 w-3.5 text-[#3F806F]" aria-hidden="true" />
                      View document
                    </button>
                  ) : (
                    <span className="text-xs text-[#78847E]">
                      Original file unavailable in storage
                    </span>
                  )}

                  {doc.can_resume_review ? (
                    <Link
                      to={`/health/documents/new?documentId=${encodeURIComponent(doc.id)}`}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-[#3F806F] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#356c5e]"
                    >
                      <FileCheck2 className="h-3.5 w-3.5" aria-hidden="true" />
                      Continue pending review
                    </Link>
                  ) : doc.has_extracted_data || doc.verified_record_count > 0 ? (
                    <Link
                      to={`/health/documents/new?documentId=${encodeURIComponent(doc.id)}`}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-[#3F806F] px-3 py-1.5 text-xs font-semibold text-[#3F806F] hover:bg-[#E5EEE7]"
                    >
                      <FileCheck2 className="h-3.5 w-3.5" aria-hidden="true" />
                      View extracted results
                    </Link>
                  ) : null}

                  {doc.can_retry_extraction ? (
                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={() => void handleRetryExtraction(doc)}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-[#3F806F] bg-[#FFFFFF] px-3 py-1.5 text-xs font-semibold text-[#3F806F] hover:bg-[#E5EEE7] disabled:opacity-50"
                    >
                      {isBusy ? (
                        <LoaderCircle className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                      )}
                      {isBusy ? 'Retrying…' : 'Retry extraction'}
                    </button>
                  ) : null}

                  {doc.recovery_needed ? (
                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={() => void handleRecover(doc)}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-amber-300 bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-900 hover:bg-amber-100 disabled:opacity-50"
                    >
                      <Wrench className="h-3.5 w-3.5" aria-hidden="true" />
                      Recover status
                    </button>
                  ) : null}

                  <button
                    type="button"
                    disabled={isBusy}
                    onClick={() => {
                      setEditingDocId(editingDocId === doc.id ? null : doc.id);
                      setEditingName(doc.display_name);
                      setActionError('');
                    }}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-[#E5E9E5] bg-white px-3 py-1.5 text-xs font-medium text-[#52645C] hover:bg-[#F7F8F4] hover:text-[#283A35] disabled:opacity-50"
                  >
                    <Pencil className="h-3.5 w-3.5 text-[#3F806F]" aria-hidden="true" />
                    Edit name
                  </button>
                </div>

                {editingDocId === doc.id ? (
                  <div className="rounded-lg border border-[#D4E4DC] bg-[#F7F8F4] p-3">
                    <label
                      htmlFor={`rename-doc-${doc.id}`}
                      className="block text-xs font-semibold text-[#52645C]"
                    >
                      Record display name (original file "{doc.file_name}" stays unchanged)
                    </label>
                    <div className="mt-2 flex flex-wrap items-center gap-2">
                      <input
                        id={`rename-doc-${doc.id}`}
                        type="text"
                        maxLength={200}
                        value={editingName}
                        onChange={(event) => setEditingName(event.target.value)}
                        className="min-w-[220px] flex-1 rounded-lg border border-[#D8E0DA] bg-white px-3 py-1.5 text-sm text-[#283A35]"
                      />
                      <button
                        type="button"
                        disabled={isBusy || !editingName.trim()}
                        onClick={() => void handleSaveDisplayName(doc)}
                        className="rounded-lg bg-[#3F806F] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#356c5e] disabled:opacity-50"
                      >
                        {isBusy ? 'Saving…' : 'Save name'}
                      </button>
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => {
                          setEditingDocId(null);
                          setEditingName('');
                        }}
                        className="rounded-lg border border-[#E5E9E5] bg-white px-3 py-1.5 text-xs font-medium text-[#52645C] hover:bg-[#F7F8F4]"
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                ) : null}
              </Card>
            );
          })}
        </div>
      )}

      <DocumentPreviewModal
        documentId={previewDoc?.id ?? null}
        displayName={previewDoc?.display_name}
        fileName={previewDoc?.file_name ?? ''}
        fileFormat={previewDoc?.file_format}
        onClose={() => setPreviewDoc(null)}
      />
    </div>
  );
}
