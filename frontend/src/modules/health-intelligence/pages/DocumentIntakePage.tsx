import { useEffect, useMemo, useState, type ChangeEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  CheckCircle2,
  Eye,
  FileImage,
  FileText,
  FileUp,
  FolderOpen,
  LoaderCircle,
  RotateCcw,
} from "lucide-react";
import { useAuth } from "../../../auth";
import { Card, PageHeader } from "../../../components";
import { useDocumentTitle } from "../../../hooks/useDocumentTitle";
import { useActiveProfile } from "../context/ActiveProfileContext";
import { DocumentPreviewModal } from "../components/DocumentPreviewModal";
import {
  createOwnedHealthProfile,
  listOwnedHealthProfiles,
  type HealthProfileOption,
} from "../services/healthProfiles";
import {
  HEALTH_INTELLIGENCE_QUERY_KEY,
  SUPPORTED_DOCUMENT_ACCEPT,
  classifyDraftValidation,
  prescriptionHasConfirmableMedicationNames,
  refreshHealthIntelligence,
  toConfirmationRecords,
  toLabReviewCorrectionsPayload,
  toLabReviewDrafts,
  validateSelectedDocumentFile,
  type LabReviewDraft,
  type MedicalDocumentType,
  type PersistedDocumentResponse,
  type StructuredDocumentExtraction,
} from "../services/documentWorkflow";
import {
  documentWorkflow,
  getMedicalDocumentDetail,
  saveLabReviewCorrections,
  updateMedicalDocumentDisplayName,
} from "../services/documentService";

const fieldClass =
  "mt-1 w-full rounded-lg border border-[#D8E0DA] bg-white px-3 py-2 text-sm text-[#283A35]";
const labelClass = "block text-xs font-semibold text-[#52645C]";

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function safeError(error: unknown, fallback: string): string {
  const detailMessage =
    error &&
    typeof error === "object" &&
    "message" in error &&
    typeof error.message === "string" &&
    error.message.trim()
      ? error.message.trim()
      : "";
  if (error && typeof error === "object" && "status" in error) {
    const messages: Record<number, string> = {
      400:
        detailMessage ||
        "The document could not be read or was not accepted. Check that it is a valid PDF, JPG, JPEG, or PNG file and try again.",
      401: "Your session has expired. Sign in again to continue.",
      403: "You do not have permission to access this health profile or document.",
      404: "The selected health profile or document is no longer available. Refresh and try again.",
      413: detailMessage || "This document is larger than the 10 MB upload limit.",
      422:
        detailMessage ||
        "This document is no longer awaiting review or its stored extraction is invalid.",
      502: "Document extraction or persistence failed. No confirmation was reported.",
      503: "The extraction service is temporarily unavailable. Your original document remains saved; retry again later.",
      504: "Document processing timed out. Your original document remains saved; retry extraction again later.",
    };
    if (typeof error.status === "number")
      return messages[error.status] ?? fallback;
  }
  if (detailMessage) return detailMessage;
  return fallback;
}

export function DocumentIntakePage() {
  useDocumentTitle("Medical Document Review");
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const requestedDocumentId = searchParams.get("documentId")?.trim() || "";
  const { activeProfileId, setActiveProfileId, refreshProfiles } = useActiveProfile();
  const [selectedProfileId, setSelectedProfileId] = useState(activeProfileId || "");
  const [documentType, setDocumentType] =
    useState<MedicalDocumentType>("lab_report");
  const [file, setFile] = useState<File | null>(null);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [processing, setProcessing] = useState(false);
  const [loadingSavedDoc, setLoadingSavedDoc] = useState(false);
  const [retrying, setRetrying] = useState(false);
  const [document, setDocument] = useState<PersistedDocumentResponse | null>(
    null,
  );
  const [hasOriginalFile, setHasOriginalFile] = useState(false);
  const [previewModalOpen, setPreviewModalOpen] = useState(false);
  const [drafts, setDrafts] = useState<LabReviewDraft[]>([]);
  const [reviewConfirmed, setReviewConfirmed] = useState(false);
  const [reportDate, setReportDate] = useState("");
  const [savingReportDate, setSavingReportDate] = useState(false);
  const [displayNameInput, setDisplayNameInput] = useState("");
  const [savingDisplayName, setSavingDisplayName] = useState(false);
  const [savingCorrections, setSavingCorrections] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");
  const [successMessage, setSuccessMessage] = useState("");
  const [editingRows, setEditingRows] = useState<Record<string, boolean>>({});
  const [submitting, setSubmitting] = useState(false);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);

  useEffect(() => {
    if (!requestedDocumentId) return;
    let cancelled = false;
    setLoadingSavedDoc(true);
    setErrorMessage("");
    setSuccessMessage("");

    void getMedicalDocumentDetail(requestedDocumentId)
      .then((detail) => {
        if (cancelled) return;
        const docSummary = detail.document;
        const extraction =
          detail.extraction as StructuredDocumentExtraction | null;
        const mappedStatus =
          docSummary.confirmation_status === "pending_extraction" ||
          docSummary.confirmation_status === "failed"
            ? "pending"
            : "pending_confirmation";
        setDocument({
          success: true,
          message: `Loaded ${docSummary.file_name}`,
          document_id: docSummary.id,
          profile_id: docSummary.profile_id,
          storage_path: docSummary.storage_path ?? "",
          file_name: docSummary.file_name,
          display_name: docSummary.display_name,
          report_date: docSummary.report_date,
          extraction_status: mappedStatus,
          extraction: extraction ?? null,
        });
        setHasOriginalFile(docSummary.has_original_file);
        setReportDate(docSummary.report_date ?? "");
        setDisplayNameInput(docSummary.display_name || docSummary.file_name);
        setDrafts(extraction ? toLabReviewDrafts(extraction) : []);
        setReviewConfirmed(false);
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        setErrorMessage(
          safeError(error, "Could not load the selected document for review."),
        );
      })
      .finally(() => {
        if (!cancelled) setLoadingSavedDoc(false);
      });

    return () => {
      cancelled = true;
    };
  }, [requestedDocumentId]);

  const selectedFileMeta = useMemo(() => {
    if (!file) return null;
    try {
      return validateSelectedDocumentFile(file);
    } catch {
      return null;
    }
  }, [file]);

  useEffect(() => {
    if (
      !file ||
      !selectedFileMeta?.isImage ||
      typeof URL === "undefined" ||
      typeof URL.createObjectURL !== "function"
    ) {
      setPreviewUrl(null);
      return;
    }
    const objectUrl = URL.createObjectURL(file);
    setPreviewUrl(objectUrl);
    return () => {
      URL.revokeObjectURL(objectUrl);
    };
  }, [file, selectedFileMeta]);

  const profilesQuery = useQuery({
    queryKey: [...HEALTH_INTELLIGENCE_QUERY_KEY, "profiles", user?.id],
    queryFn: () => listOwnedHealthProfiles(user!.id),
    enabled: Boolean(user?.id),
  });
  const profiles = profilesQuery.data ?? [];
  useEffect(() => {
    if (activeProfileId) {
      setSelectedProfileId(activeProfileId);
    }
  }, [activeProfileId]);
  const effectiveProfileId = selectedProfileId || activeProfileId || profiles[0]?.id || "";
  const fullName =
    typeof user?.user_metadata?.full_name === "string"
      ? user.user_metadata.full_name.trim()
      : "";
  const reviewValidation = useMemo(
    () => toConfirmationRecords(drafts),
    [drafts],
  );
  const draftStatuses = useMemo(
    () => drafts.map((draft) => classifyDraftValidation(draft)),
    [drafts],
  );
  const invalidIncludedCount = useMemo(
    () =>
      drafts.filter(
        (draft, idx) => !draft.excluded && draftStatuses[idx]?.hasInvalidValue,
      ).length,
    [drafts, draftStatuses],
  );
  const isEditablePendingLab =
    document?.extraction?.document_type === "lab_report" &&
    document.extraction.verification_status === "pending_user_confirmation";
  const prescriptionConfirmable = Boolean(
    document?.extraction &&
      prescriptionHasConfirmableMedicationNames(document.extraction),
  );

  const handleCreateProfile = async () => {
    if (!user?.id) return;
    setErrorMessage("");
    try {
      const created = await createOwnedHealthProfile(user.id, fullName);
      await refreshProfiles();
      await queryClient.invalidateQueries({
        queryKey: [...HEALTH_INTELLIGENCE_QUERY_KEY, "profiles", user.id],
      });
      setSelectedProfileId(created.id);
      setActiveProfileId(created.id);
    } catch (error) {
      setErrorMessage(
        safeError(error, "Could not create your health profile."),
      );
    }
  };

  const handleFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    const selectedFile = event.target.files?.[0] ?? null;
    setDocument(null);
    setDrafts([]);
    setSuccessMessage("");
    setReviewConfirmed(false);
    setReportDate("");
    setErrorMessage("");
    if (!selectedFile) {
      setFile(null);
      return;
    }
    try {
      validateSelectedDocumentFile(selectedFile);
      setFile(selectedFile);
    } catch (error) {
      setFile(null);
      event.target.value = "";
      setErrorMessage(
        error instanceof Error && error.message
          ? error.message
          : "Choose a valid PDF, JPG, JPEG, or PNG file.",
      );
    }
  };

  const handleUpload = async () => {
    if (!file || !effectiveProfileId) return;

    setErrorMessage("");
    setSuccessMessage("");
    setUploadProgress(0);
    setProcessing(true);

    try {
      const result = await documentWorkflow.upload(
        file,
        effectiveProfileId,
        documentType,
        setUploadProgress,
      );

      setDocument(result);
      setHasOriginalFile(Boolean(result.storage_path));
      setReportDate(result.report_date ?? "");
      setDisplayNameInput(
        result.display_name ||
          result.extraction?.display_name ||
          result.file_name ||
          result.extraction?.filename ||
          file.name,
      );

      setDrafts(result.extraction ? toLabReviewDrafts(result.extraction) : []);

      setReviewConfirmed(false);
      await refreshHealthIntelligence(queryClient);

      if (result.extraction_status === "pending") {
        setSuccessMessage(
          "Your document was saved securely. AI extraction is pending. You do not need to upload it again.",
        );
      }
    } catch (error) {
      setErrorMessage(
        safeError(error, "Upload or extraction failed. No review was started."),
      );
    } finally {
      setProcessing(false);
      setUploadProgress(null);
    }
  };

  const handleRetryExtraction = async () => {
    if (
      !document || document.extraction || document.extraction_status !== "pending" || retrying
    ) return;

    const savedDocument = document;
    setRetrying(true);
    setErrorMessage("");
    setSuccessMessage("");
    try {
      const result = await documentWorkflow.retryExtraction(savedDocument.document_id);
      if (result.profile_id !== savedDocument.profile_id) {
        throw new Error("The retry response did not match the saved health profile. The document remains pending.");
      }

      setDocument(result);
      setHasOriginalFile(Boolean(result.storage_path));
      setReportDate(result.report_date ?? "");
      setDisplayNameInput(
        result.display_name ||
          result.extraction?.display_name ||
          result.file_name ||
          result.extraction?.filename ||
          "",
      );
      setDrafts(result.extraction ? toLabReviewDrafts(result.extraction) : []);
      setReviewConfirmed(false);
      await refreshHealthIntelligence(queryClient);

      if (result.extraction_status === "pending") {
        setSuccessMessage("Extraction is still unavailable. Your original document remains saved, and you can retry again later.");
      } else if (result.extraction?.document_type === "prescription") {
        setSuccessMessage("Prescription extraction completed. Review the read-only medication details before confirming or rejecting it.");
      } else {
        setSuccessMessage("Laboratory extraction completed. Review the read-only results before confirming them.");
      }
    } catch (error) {
      setErrorMessage(safeError(
        error,
        "Extraction retry failed. Your saved document is unchanged; you can retry again.",
      ));
    } finally {
      setRetrying(false);
    }
  };

  const handleSaveDisplayName = async () => {
    if (!document || !displayNameInput.trim() || savingDisplayName) return;
    setSavingDisplayName(true);
    setErrorMessage("");
    setSuccessMessage("");
    try {
      const updated = await updateMedicalDocumentDisplayName(
        document.document_id,
        displayNameInput,
      );
      setDocument((current) =>
        current
          ? {
              ...current,
              display_name: updated.display_name,
              extraction: current.extraction
                ? { ...current.extraction, display_name: updated.display_name }
                : null,
            }
          : current,
      );
      setDisplayNameInput(updated.display_name);
      await refreshHealthIntelligence(queryClient);
      setSuccessMessage(
        `Record name updated to "${updated.display_name}" while preserving original file "${updated.file_name}".`,
      );
    } catch (error) {
      setErrorMessage(
        safeError(error, "The record display name could not be updated."),
      );
    } finally {
      setSavingDisplayName(false);
    }
  };

  const updateDraftField = (
    key: string,
    patch: Partial<LabReviewDraft>,
  ) => {
    setDrafts((current) =>
      current.map((item) => (item.key === key ? { ...item, ...patch } : item)),
    );
  };

  const handleExcludeInvalidRows = () => {
    setDrafts((current) =>
      current.map((item) => {
        const status = classifyDraftValidation(item);
        return status.hasInvalidValue ? { ...item, excluded: true } : item;
      }),
    );
  };

  const handleSaveCorrections = async () => {
    if (!document || !isEditablePendingLab || savingCorrections) return;
    setSavingCorrections(true);
    setErrorMessage("");
    setSuccessMessage("");
    try {
      const payload = toLabReviewCorrectionsPayload(drafts);
      const updated = await saveLabReviewCorrections(
        document.document_id,
        payload,
      );
      setDocument((current) =>
        current ? { ...current, extraction: updated.extraction } : current,
      );
      setDrafts(toLabReviewDrafts(updated.extraction));
      setSuccessMessage(
        "Review corrections saved. Original OCR source text remains preserved.",
      );
    } catch (error) {
      setErrorMessage(
        safeError(error, "Could not save your review corrections."),
      );
    } finally {
      setSavingCorrections(false);
    }
  };

  const handleSaveReportDate = async () => {
    if (!document || !reportDate || savingReportDate) return;
    setSavingReportDate(true);
    setErrorMessage("");
    setSuccessMessage("");
    try {
      const result = await documentWorkflow.saveReportDate(
        document.document_id,
        reportDate,
      );
      setDocument((current) =>
        current ? { ...current, report_date: result.report_date } : current,
      );
      setSuccessMessage("Report date saved. It will be used in your health timeline and report comparison.");
    } catch (error) {
      setErrorMessage(safeError(error, "The report date could not be saved."));
    } finally {
      setSavingReportDate(false);
    }
  };

  const handleConfirm = async () => {
    if (
      !document?.extraction ||
      !reviewConfirmed ||
      document.extraction.verification_status !== "pending_user_confirmation"
    ) {
      return;
    }

    const isPrescription = document.extraction.document_type === "prescription";

    if (
      isPrescription &&
      !prescriptionHasConfirmableMedicationNames(document.extraction)
    ) {
      return;
    }

    if (!isPrescription && reviewValidation.error) return;

    setSubmitting(true);
    setErrorMessage("");
    setSuccessMessage("");

    try {
      if (isPrescription) {
        const result = await documentWorkflow.confirmPrescription(
          document.document_id,
        );

        await refreshHealthIntelligence(queryClient);

        setDocument((current) =>
          current
            ? {
                ...current,
                extraction: current.extraction
                  ? {
                      ...current.extraction,
                      verification_status: "confirmed",
                    }
                  : null,
              }
            : current,
        );

        setSuccessMessage(
          result.status === "already_confirmed"
            ? "This prescription was already confirmed. Your history has been refreshed."
            : `Confirmed. ${result.items_inserted} prescription item${result.items_inserted === 1 ? "" : "s"} saved.`,
        );
      } else {
        if (reportDate) {
          const savedDate = await documentWorkflow.saveReportDate(
            document.document_id,
            reportDate,
          );
          setDocument((current) =>
            current ? { ...current, report_date: savedDate.report_date } : current,
          );
        }
        await saveLabReviewCorrections(
          document.document_id,
          toLabReviewCorrectionsPayload(drafts),
        );
        const result = await documentWorkflow.confirm(
          document.document_id,
          reviewValidation.records,
        );

        await refreshHealthIntelligence(queryClient);

        const pendingNote =
          result.pending_excluded_count && result.pending_excluded_count > 0
            ? ` ${result.pending_excluded_count} unchecked incomplete result${result.pending_excluded_count === 1 ? " remains" : "s remain"} unconfirmed in the document record.`
            : "";

        setSuccessMessage(
          result.status === "already_confirmed"
            ? "This document was already confirmed. Your dashboard has been refreshed."
            : `Confirmed. ${result.records_inserted} health record${result.records_inserted === 1 ? "" : "s"} saved and your dashboard refreshed.${pendingNote}`,
        );

        setDocument(null);
        setDrafts([]);
        setFile(null);
        setReviewConfirmed(false);
      }
    } catch (error) {
      setErrorMessage(
        safeError(
          error,
          "Confirmation failed. Your dashboard was not marked as updated.",
        ),
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handleRejectPrescription = async () => {
    if (
      !document?.extraction ||
      document.extraction.document_type !== "prescription" ||
      document.extraction.verification_status !== "pending_user_confirmation"
    ) {
      return;
    }

    setSubmitting(true);
    setErrorMessage("");
    setSuccessMessage("");

    try {
      const result = await documentWorkflow.rejectPrescription(
        document.document_id,
      );

      await refreshHealthIntelligence(queryClient);

      setDocument((current) =>
        current
          ? {
              ...current,
              extraction: current.extraction
                ? {
                    ...current.extraction,
                    verification_status: "rejected",
                  }
                : null,
            }
          : current,
      );

      setReviewConfirmed(false);

      setSuccessMessage(
        result.status === "already_rejected"
          ? "This prescription was already rejected."
          : "Prescription rejected. No medication items were added to verified history.",
      );
    } catch (error) {
      setErrorMessage(
        safeError(
          error,
          "Could not reject this prescription. Its review status was not changed.",
        ),
      );
    } finally {
      setSubmitting(false);
    }
  };
  const hasReview = Boolean(document);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Medical Document Review"
        subtitle="Upload a PDF, JPG, JPEG, or PNG report and review extracted results. Confirmation saves the extracted values as verified health records."
        actions={
          <div className="flex flex-wrap items-center gap-3">
            <Link
              to="/health/documents"
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] px-3 py-1.5 text-sm font-medium text-[#283A35] hover:bg-[#E5EEE7]"
            >
              <FolderOpen className="h-4 w-4 text-[#3F806F]" aria-hidden="true" />
              Document Library
            </Link>
            <Link
              to="/health"
              className="text-sm font-semibold text-[#3F806F] hover:underline"
            >
              Back to dashboard
            </Link>
          </div>
        }
      />

      {loadingSavedDoc && (
        <div role="status" className="flex items-center gap-2 rounded-lg border border-[#E5E9E5] bg-white p-4 text-sm text-[#52645C]">
          <LoaderCircle className="h-4 w-4 animate-spin text-[#3F806F]" />
          Loading saved medical document…
        </div>
      )}

      {errorMessage && (
        <div
          role="alert"
          className="flex gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800"
        >
          <AlertCircle className="h-4 w-4 shrink-0" />
          {errorMessage}
        </div>
      )}
      {successMessage && (
        <div
          role="status"
          className="flex gap-2 rounded-lg border border-[#D4E4DC] bg-[#E5EEE7] p-3 text-sm text-[#283A35]"
        >
          <CheckCircle2 className="h-4 w-4 shrink-0 text-[#3F806F]" />
          {successMessage}
        </div>
      )}

      {!hasReview && !loadingSavedDoc && (
        <Card>
          <h2 className="text-base font-semibold">Upload a medical document</h2>
          <p className="mt-1 text-sm text-[#78847E]">
            PDF, JPG, JPEG, or PNG up to 10 MB. OCR and configured Gemini
            extraction run on the authenticated backend.
          </p>
          {profilesQuery.isError && (
            <p role="alert" className="mt-3 text-sm text-red-700">
              Could not load your profiles. Check your sign-in and retry.
            </p>
          )}
          {profiles.length > 0 ? (
            <label className={`${labelClass} mt-5`}>
              Health profile
              <select
                className={fieldClass}
                value={selectedProfileId || profiles[0]?.id || ""}
                onChange={(event) => setSelectedProfileId(event.target.value)}
              >
                {profiles.map((profile: HealthProfileOption) => (
                  <option key={profile.id} value={profile.id}>
                    {profile.full_name}
                  </option>
                ))}
              </select>
            </label>
          ) : profilesQuery.isLoading ? (
            <p className="mt-4 text-sm">Loading your health profiles…</p>
          ) : (
            <div className="mt-4 rounded-lg bg-[#F7F8F4] p-3 text-sm">
              <p>No health profile is linked to this account.</p>
              <button
                type="button"
                onClick={() => void handleCreateProfile()}
                disabled={!fullName}
                className="mt-2 rounded-lg bg-[#3F806F] px-3 py-2 font-semibold text-white disabled:opacity-50"
              >
                Create my health profile
              </button>
              {!fullName && (
                <p className="mt-2 text-xs text-[#78847E]">
                  Add a full name to your account profile before creating a
                  health profile.
                </p>
              )}
            </div>
          )}
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <label className={labelClass}>
              Document type
              <select
                className={fieldClass}
                value={documentType}
                onChange={(event) =>
                  setDocumentType(event.target.value as MedicalDocumentType)
                }
              >
                <option value="lab_report">Lab report</option>
                <option value="prescription">Prescription</option>
              </select>
            </label>
            <label className={labelClass}>
              Medical document
              <input
                className={`${fieldClass} file:mr-3 file:rounded-md file:border-0 file:bg-[#E5EEE7] file:px-3 file:py-1 file:font-semibold`}
                type="file"
                accept={SUPPORTED_DOCUMENT_ACCEPT}
                onChange={handleFileChange}
              />
            </label>
          </div>
          {file && selectedFileMeta && (
            <div className="mt-4 rounded-lg border border-[#E5E9E5] bg-[#F7F8F4] p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 text-sm text-[#283A35]">
                  {selectedFileMeta.isImage ? (
                    <FileImage className="h-4 w-4 shrink-0 text-[#3F806F]" aria-hidden="true" />
                  ) : (
                    <FileText className="h-4 w-4 shrink-0 text-[#3F806F]" aria-hidden="true" />
                  )}
                  <span className="break-all font-medium">{file.name}</span>
                </div>
                <span className="rounded-full border border-[#D4E4DC] bg-[#E5EEE7] px-2.5 py-0.5 text-xs font-semibold text-[#283A35]">
                  {selectedFileMeta.label} · {formatFileSize(file.size)}
                </span>
              </div>
              {previewUrl && (
                <div className="mt-3">
                  <img
                    src={previewUrl}
                    alt={`Preview of ${file.name}`}
                    className="max-h-64 w-auto rounded-lg border border-[#E5E9E5] bg-white object-contain"
                  />
                </div>
              )}
            </div>
          )}
          {processing && (
            <div className="mt-4 flex items-center gap-2 text-sm" role="status">
              <LoaderCircle className="h-4 w-4 animate-spin" />
              {uploadProgress !== null && uploadProgress < 100
                ? `Uploading document (${uploadProgress}%)…`
                : "Processing document with OCR and Gemini…"}
            </div>
          )}
          <button
            type="button"
            onClick={() => void handleUpload()}
            disabled={!file || !effectiveProfileId || processing}
            className="mt-5 inline-flex items-center gap-2 rounded-lg bg-[#3F806F] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#356c5e] disabled:cursor-not-allowed disabled:opacity-50"
          >
            <FileUp className="h-4 w-4" />
            {processing ? "Processing…" : "Upload and extract"}
          </button>
        </Card>
      )}

      {/* Document saved, but AI extraction is still pending */}
      {document && document.extraction_status === "pending" && !document.extraction && (
        <Card>
          <div className="flex items-center gap-2">
            <FileUp className="h-5 w-5 text-[#3F806F]" />
            <div>
              <h2 className="text-base font-semibold">
                {document.display_name || document.file_name || "Document saved successfully"}
              </h2>
              {document.file_name && document.display_name !== document.file_name ? (
                <p className="text-xs text-[#78847E]">Original file: {document.file_name}</p>
              ) : null}
            </div>
          </div>

          <p className="mt-2 text-sm text-[#52645C]">
            Your original document has been stored securely, but structured
            extraction has not completed yet.
          </p>

          <div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 p-3">
            <p className="text-sm font-semibold text-amber-900">
              Extraction pending
            </p>
            <p className="mt-1 text-sm text-amber-800">
              The extraction process could not be completed or saved yet. Your
              original document has not been lost.
            </p>
          </div>

          <p className="mt-3 text-xs text-[#78847E]">
            Document ID: {document.document_id}
          </p>

          <p className="mt-1 text-xs text-[#78847E]">
            No medical records have been confirmed or added to verified history.
          </p>

          <div className="mt-4 flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={() => void handleRetryExtraction()}
              disabled={retrying}
              className="inline-flex items-center gap-2 rounded-lg bg-[#3F806F] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#356c5e] disabled:cursor-not-allowed disabled:opacity-50"
            >
              {retrying ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <RotateCcw className="h-4 w-4" />}
              {retrying ? "Retrying extraction..." : "Retry extraction"}
            </button>
            {hasOriginalFile && (
              <button
                type="button"
                onClick={() => setPreviewModalOpen(true)}
                className="inline-flex items-center gap-2 rounded-lg border border-[#D4E4DC] bg-white px-4 py-2.5 text-sm font-semibold text-[#283A35] hover:bg-[#E5EEE7]"
              >
                <Eye className="h-4 w-4 text-[#3F806F]" aria-hidden="true" />
                View original document
              </button>
            )}
            <button
              type="button"
              onClick={() => {
                setDocument(null);
                setDrafts([]);
                setFile(null);
                setHasOriginalFile(false);
                setReviewConfirmed(false);
                setSuccessMessage("");
                setErrorMessage("");
                if (requestedDocumentId) setSearchParams({});
              }}
              disabled={retrying}
              className="text-sm font-medium text-[#52645C] hover:text-[#283A35] disabled:opacity-50"
            >
              Close
            </button>
          </div>
        </Card>
      )}

      {/* Normal extracted information review */}
      {document?.extraction && (
        <Card>
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold">
                {document.display_name ||
                  document.file_name ||
                  document.extraction.filename}
              </h2>
              <p className="mt-1 text-sm text-[#78847E]">
                Original file:{" "}
                <span className="font-medium text-[#283A35]">
                  {document.file_name || document.extraction.filename}
                </span>{" "}
                · {document.extraction.total_pages} page(s) ·{" "}
                {document.extraction.extraction_status.replace("_", " ")}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {hasOriginalFile && (
                <button
                  type="button"
                  onClick={() => setPreviewModalOpen(true)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[#D4E4DC] bg-white px-3 py-1.5 text-xs font-semibold text-[#283A35] hover:bg-[#E5EEE7]"
                >
                  <Eye className="h-3.5 w-3.5 text-[#3F806F]" aria-hidden="true" />
                  View original document
                </button>
              )}
              <span
                className={`rounded-full px-3 py-1 text-xs font-semibold ${document.extraction.verification_status === "confirmed" ? "bg-emerald-50 text-emerald-800" : document.extraction.verification_status === "rejected" ? "bg-red-50 text-red-800" : "bg-amber-50 text-amber-800"}`}
              >
                {document.extraction.verification_status === "confirmed"
                  ? "Confirmed"
                  : document.extraction.verification_status === "rejected"
                    ? "Rejected"
                    : "Pending your confirmation"}
              </span>
            </div>
          </div>
          {document.extraction.warnings.length > 0 && (
            <div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
              <strong>Review notes</strong>
              <ul className="mt-1 list-disc pl-5">
                {document.extraction.warnings.map((warning, index) => (
                  <li key={index}>{warning}</li>
                ))}
              </ul>
            </div>
          )}
          {document.extraction.ocr_required && (
            <p className="mt-3 text-xs text-[#78847E]">
              OCR was used for pages:{" "}
              {document.extraction.ocr_required_pages.join(", ") ||
                "not reported"}
              {document.extraction.ocr_failed_pages.length
                ? `. OCR failed on pages ${document.extraction.ocr_failed_pages.join(", ")}.`
                : ""}
            </p>
          )}

          <div className="mt-4 rounded-lg border border-[#E5E9E5] bg-[#F7F8F4] p-4">
            <label htmlFor="document-display-name" className={labelClass}>
              Record display name
            </label>
            <p className="mt-1 text-xs text-[#78847E]">
              Generated from extracted laboratory/report details when available. Editing this name never changes your original uploaded file ({document.file_name || document.extraction.filename}).
            </p>
            <div className="mt-2.5 flex flex-wrap items-center gap-2">
              <input
                id="document-display-name"
                type="text"
                maxLength={200}
                value={displayNameInput}
                onChange={(event) => setDisplayNameInput(event.target.value)}
                className="min-w-[240px] flex-1 rounded-lg border border-[#D8E0DA] bg-white px-3 py-2 text-sm text-[#283A35]"
              />
              <button
                type="button"
                onClick={() => void handleSaveDisplayName()}
                disabled={
                  !displayNameInput.trim() || savingDisplayName || submitting
                }
                className="rounded-lg border border-[#3F806F] bg-white px-3 py-2 text-sm font-semibold text-[#3F806F] hover:bg-[#E5EEE7] disabled:cursor-not-allowed disabled:opacity-50"
              >
                {savingDisplayName ? "Saving…" : "Save name"}
              </button>
            </div>
          </div>

          {document.extraction.document_type === "lab_report" ? (
            <div className="mt-5 space-y-4">
              {document.extraction.verification_status === "pending_user_confirmation" && (
                <div className="rounded-lg border border-[#D4E4DC] bg-[#F7F8F4] p-4">
                  <label htmlFor="lab-report-date" className={labelClass}>
                    Report or collection date
                  </label>
                  <p className="mt-1 text-xs text-[#78847E]">
                    {reportDate
                      ? "Confirm or correct the date extracted from the report."
                      : "No clear report date was extracted. Leave this blank if you are unsure; the upload date is never substituted."}
                  </p>
                  <div className="mt-3 flex flex-wrap items-end gap-3">
                    <input
                      id="lab-report-date"
                      type="date"
                      value={reportDate}
                      onChange={(event) => setReportDate(event.target.value)}
                      className="rounded-lg border border-[#D8E0DA] bg-white px-3 py-2 text-sm text-[#283A35]"
                    />
                    <button
                      type="button"
                      onClick={() => void handleSaveReportDate()}
                      disabled={!reportDate || savingReportDate || submitting}
                      className="rounded-lg border border-[#3F806F] px-3 py-2 text-sm font-semibold text-[#3F806F] hover:bg-white disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      {savingReportDate ? "Saving date…" : "Save report date"}
                    </button>
                  </div>
                </div>
              )}
              {drafts.length === 0 && (
                <p className="rounded-lg bg-[#F7F8F4] p-3 text-sm">
                  No lab results were extracted. No health records can be
                  confirmed from this document.
                </p>
              )}
              {isEditablePendingLab && drafts.length > 0 && (
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[#D4E4DC] bg-[#F7F8F4] px-4 py-3 text-xs text-[#283A35]">
                  <div>
                    <span className="font-semibold">
                      Ready to confirm: {reviewValidation.records.length}
                    </span>
                    {reviewValidation.excludedCount > 0 ? (
                      <span className="ml-3 text-[#52645C]">
                        Excluded (remains pending): {reviewValidation.excludedCount}
                      </span>
                    ) : null}
                    {invalidIncludedCount > 0 ? (
                      <span className="ml-3 font-semibold text-red-700">
                        Needs correction or exclusion: {invalidIncludedCount}
                      </span>
                    ) : null}
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    {invalidIncludedCount > 0 ? (
                      <button
                        type="button"
                        onClick={handleExcludeInvalidRows}
                        className="rounded-lg border border-amber-300 bg-amber-50 px-2.5 py-1 text-xs font-semibold text-amber-900 hover:bg-amber-100"
                      >
                        Exclude incomplete rows
                      </button>
                    ) : null}
                    <button
                      type="button"
                      onClick={() => void handleSaveCorrections()}
                      disabled={savingCorrections || submitting}
                      className="rounded-lg border border-[#3F806F] bg-white px-2.5 py-1 text-xs font-semibold text-[#3F806F] hover:bg-[#E5EEE7] disabled:opacity-50"
                    >
                      {savingCorrections ? "Saving edits…" : "Save edits"}
                    </button>
                  </div>
                </div>
              )}
              {drafts.map((draft, index) => {
                const status = draftStatuses[index];
                const isIncluded = !draft.excluded;
                const isUnavailableRow =
                  draft.excluded && status.hasUnavailableValue;
                const rowNeedsAttention =
                  !draft.excluded &&
                  (status.hasInvalidValue || status.hasNormalizationWarning);
                const isRowEditing = Boolean(
                  editingRows[draft.key] ||
                    (isEditablePendingLab && rowNeedsAttention),
                );
                return (
                  <fieldset
                    key={draft.key}
                    className={`rounded-lg border p-4 ${
                      isUnavailableRow
                        ? "border-[#E5E9E5] bg-[#F7F8F4]/70"
                        : draft.excluded
                          ? "border-[#E5E9E5] bg-[#F7F8F4]/60 opacity-80"
                          : status.hasInvalidValue
                            ? "border-red-300 bg-red-50/30"
                            : status.hasNormalizationWarning
                              ? "border-amber-300 bg-amber-50/20"
                              : "border-[#D4E4DC]"
                    }`}
                  >
                    <legend className="px-1 text-sm font-semibold">
                      Result {index + 1}
                      {draft.test_name ? ` · ${draft.test_name}` : ""}
                    </legend>

                    <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5 text-[11px] font-semibold">
                        {isUnavailableRow ? (
                          <span className="rounded-full border border-[#E5E9E5] bg-white px-2.5 py-0.5 text-[#78847E]">
                            Not available in document — stays unconfirmed
                          </span>
                        ) : draft.excluded ? (
                          <span className="rounded-full border border-[#E5E9E5] bg-[#F7F8F4] px-2.5 py-0.5 text-[#78847E]">
                            Excluded — stays unconfirmed
                          </span>
                        ) : status.hasInvalidValue ? (
                          <span className="rounded-full border border-red-200 bg-red-50 px-2.5 py-0.5 text-red-800">
                            Uncertain or invalid value
                          </span>
                        ) : (
                          <span className="rounded-full border border-[#D4E4DC] bg-[#E5EEE7] px-2.5 py-0.5 text-[#283A35]">
                            Extracted — ready to confirm
                          </span>
                        )}
                        {status.hasNormalizationWarning ? (
                          <span className="rounded-full border border-amber-200 bg-amber-50 px-2.5 py-0.5 text-amber-900">
                            OCR normalization warning
                          </span>
                        ) : null}
                      </div>
                      {isEditablePendingLab && (
                        <div className="flex flex-wrap items-center gap-3">
                          <button
                            type="button"
                            onClick={() =>
                              setEditingRows((current) => ({
                                ...current,
                                [draft.key]: !isRowEditing,
                              }))
                            }
                            className="text-xs font-semibold text-[#3F806F] hover:underline"
                          >
                            {isRowEditing ? "Done editing" : "Edit"}
                          </button>
                          <label className="inline-flex items-center gap-1.5 text-xs font-medium text-[#283A35]">
                            <input
                              type="checkbox"
                              checked={isIncluded}
                              onChange={(event) =>
                                updateDraftField(draft.key, {
                                  excluded: !event.target.checked,
                                })
                              }
                            />
                            Include in confirmation
                          </label>
                        </div>
                      )}
                    </div>

                    {isEditablePendingLab && isRowEditing ? (
                      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
                        <label className={`${labelClass} lg:col-span-2`}>
                          Test name
                          <input
                            type="text"
                            className={fieldClass}
                            value={draft.test_name}
                            onChange={(event) =>
                              updateDraftField(draft.key, {
                                test_name: event.target.value,
                              })
                            }
                          />
                        </label>
                        <label className={labelClass}>
                          Numeric value
                          <input
                            type="text"
                            inputMode="decimal"
                            placeholder="e.g. 0.5"
                            className={fieldClass}
                            value={draft.value}
                            onChange={(event) =>
                              updateDraftField(draft.key, {
                                value: event.target.value,
                              })
                            }
                          />
                        </label>
                        <label className={labelClass}>
                          Unit (optional)
                          <input
                            type="text"
                            placeholder="e.g. %"
                            className={fieldClass}
                            value={draft.unit}
                            onChange={(event) =>
                              updateDraftField(draft.key, {
                                unit: event.target.value,
                              })
                            }
                          />
                        </label>
                        <label className={labelClass}>
                          Flag / Status
                          <input
                            type="text"
                            placeholder="H, L, Negative…"
                            className={fieldClass}
                            value={draft.status}
                            onChange={(event) =>
                              updateDraftField(draft.key, {
                                status: event.target.value,
                              })
                            }
                          />
                        </label>
                        <div className="grid grid-cols-2 gap-2">
                          <label className={labelClass}>
                            Ref min
                            <input
                              type="text"
                              inputMode="decimal"
                              placeholder="Min"
                              className={fieldClass}
                              value={draft.reference_min}
                              onChange={(event) =>
                                updateDraftField(draft.key, {
                                  reference_min: event.target.value,
                                })
                              }
                            />
                          </label>
                          <label className={labelClass}>
                            Ref max
                            <input
                              type="text"
                              inputMode="decimal"
                              placeholder="Max"
                              className={fieldClass}
                              value={draft.reference_max}
                              onChange={(event) =>
                                updateDraftField(draft.key, {
                                  reference_max: event.target.value,
                                })
                              }
                            />
                          </label>
                        </div>
                      </div>
                    ) : (
                      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                        <div>
                          <span className={labelClass}>Test name</span>
                          <p className="mt-1 text-sm">
                            {draft.test_name || "Not available in report"}
                          </p>
                        </div>
                        <div>
                          <span className={labelClass}>Value</span>
                          <p className="mt-1 text-sm">
                            {draft.value
                              ? `${draft.value}${draft.unit ? ` ${draft.unit}` : ""}`
                              : draft.status
                                ? `${draft.status}${draft.unit ? ` (${draft.unit})` : ""}`
                                : "Not available in report"}
                          </p>
                        </div>
                        <div>
                          <span className={labelClass}>Flag / Status</span>
                          <p className="mt-1 text-sm">
                            {draft.status || "None recorded"}
                          </p>
                        </div>
                        <div>
                          <span className={labelClass}>Reference range</span>
                          <p className="mt-1 text-sm">
                            {draft.reference_range || "Not available in report"}
                          </p>
                        </div>
                      </div>
                    )}

                    {status.valueError && isIncluded ? (
                      <p className="mt-2 text-xs font-medium text-red-700" role="alert">
                        {status.valueError}
                      </p>
                    ) : null}

                    <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-[#78847E]">
                      <span>
                        Extracted raw value: {draft.source_value || "None"}
                      </span>
                      <span>
                        Printed range: {draft.reference_range || "Not provided"}
                      </span>
                    </div>

                    {draft.evidence_text && (
                      <p className="mt-2 rounded bg-[#F7F8F4] p-2 text-xs text-[#52645C]">
                        Source text: {draft.evidence_text}
                      </p>
                    )}
                    {draft.normalization_warning && (
                      <p className="mt-2 text-xs text-amber-800">
                        Normalization note: {draft.normalization_warning}
                      </p>
                    )}
                    {draft.needs_review &&
                      draft.review_reason &&
                      draft.review_reason !== draft.normalization_warning && (
                        <p className="mt-1 text-xs text-amber-800">
                          Needs attention: {draft.review_reason}
                        </p>
                      )}
                  </fieldset>
                );
              })}
            </div>
          ) : (
            <div className="mt-5 space-y-3">
              {document.extraction.extracted_fields.medications.length ===
                0 && (
                <p className="rounded-lg bg-[#F7F8F4] p-3 text-sm">
                  No medication items were extracted. This prescription cannot
                  be confirmed.
                </p>
              )}
              {document.extraction.extracted_fields.medications.map(
                (medication, index) => (
                  <div
                    key={index}
                    className="rounded-lg border border-[#E5E9E5] p-3"
                  >
                    <h3 className="font-semibold">
                      {medication.medicine_name || `Medication ${index + 1}`}
                    </h3>
                    <p className="mt-1 text-sm">
                      {[
                        medication.dosage,
                        medication.frequency,
                        medication.duration,
                        medication.instructions,
                      ]
                        .filter(Boolean)
                        .join(" · ") || "No additional details extracted"}
                    </p>
                    {medication.evidence_text && (
                      <p className="mt-2 text-xs text-[#78847E]">
                        Source text: {medication.evidence_text}
                      </p>
                    )}
                  </div>
                ),
              )}
            </div>
          )}

          {document.extraction.verification_status ===
            "pending_user_confirmation" &&
            document.extraction.document_type === "lab_report" &&
            drafts.length > 0 && (
              <div className="mt-5 border-t border-[#E5E9E5] pt-4">
                {reviewValidation.error && (
                  <p className="mb-3 text-sm text-red-700">
                    {reviewValidation.error}
                  </p>
                )}
                <label className="flex items-start gap-2 text-sm">
                  <input
                    type="checkbox"
                    className="mt-1"
                    checked={reviewConfirmed}
                    onChange={(event) =>
                      setReviewConfirmed(event.target.checked)
                    }
                  />
                  <span>
                    I reviewed the included extracted results and confirm they
                    may be saved as verified health records.
                  </span>
                </label>
                <button
                  type="button"
                  onClick={() => void handleConfirm()}
                  disabled={
                    !reviewConfirmed ||
                    Boolean(reviewValidation.error) ||
                    submitting
                  }
                  className="mt-4 inline-flex items-center gap-2 rounded-lg bg-[#3F806F] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#356c5e] disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {submitting && (
                    <LoaderCircle className="h-4 w-4 animate-spin" />
                  )}
                  {submitting
                    ? "Saving confirmation…"
                    : "Confirm reviewed records"}
                </button>
              </div>
            )}
          {document.extraction.verification_status ===
            "pending_user_confirmation" &&
            document.extraction.document_type === "prescription" && (
              <div className="mt-5 border-t border-[#E5E9E5] pt-4">
                {document.extraction.extracted_fields.medications.length >
                  0 && (
                  <label className="flex items-start gap-2 text-sm">
                    <input
                      type="checkbox"
                      className="mt-1"
                      checked={reviewConfirmed}
                      onChange={(event) =>
                        setReviewConfirmed(event.target.checked)
                      }
                    />
                    <span>
                      I reviewed the extracted prescription and confirm that its
                      stored medication items may be saved as verified history.
                    </span>
                  </label>
                )}
                {document.extraction.extracted_fields.medications.length > 0 &&
                  !prescriptionConfirmable && (
                    <p className="mt-3 text-sm text-amber-800" role="status">
                      Confirmation is unavailable because at least one extracted medication has no name. Reject this extraction or upload a clearer document for review.
                    </p>
                  )}
                <div className="mt-4 flex flex-wrap gap-3">
                  {document.extraction.extracted_fields.medications.length >
                    0 && (
                    <button
                      type="button"
                      onClick={() => void handleConfirm()}
                      disabled={!reviewConfirmed || !prescriptionConfirmable || submitting}
                      className="inline-flex items-center gap-2 rounded-lg bg-[#3F806F] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#356c5e] disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      {submitting && (
                        <LoaderCircle className="h-4 w-4 animate-spin" />
                      )}
                      {submitting
                        ? "Saving confirmationâ€¦"
                        : "Confirm prescription"}
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => void handleRejectPrescription()}
                    disabled={submitting}
                    className="rounded-lg border border-red-200 px-4 py-2.5 text-sm font-semibold text-red-800 hover:bg-red-50 disabled:opacity-50"
                  >
                    Reject prescription
                  </button>
                </div>
              </div>
            )}
          {document.extraction.verification_status ===
            "pending_user_confirmation" && (
            <button
              type="button"
              onClick={() => {
                setDocument(null);
                setDrafts([]);
                setHasOriginalFile(false);
                setReviewConfirmed(false);
                setErrorMessage("");
                setSuccessMessage(
                  "Review closed. The document remains pending and no records were saved.",
                );
                if (requestedDocumentId) setSearchParams({});
              }}
              disabled={submitting}
              className="mt-4 inline-flex items-center gap-2 text-sm font-medium text-[#52645C] hover:text-[#283A35] disabled:opacity-50"
            >
              <RotateCcw className="h-4 w-4" />
              Close review (document remains pending)
            </button>
          )}
          {document.extraction.verification_status !==
            "pending_user_confirmation" && (
            <button
              type="button"
              onClick={() => {
                setDocument(null);
                setDrafts([]);
                setHasOriginalFile(false);
                setReviewConfirmed(false);
                setErrorMessage("");
                if (requestedDocumentId) setSearchParams({});
              }}
              className="mt-4 inline-flex items-center gap-2 text-sm font-medium text-[#52645C] hover:text-[#283A35]"
            >
              <RotateCcw className="h-4 w-4" />
              Close review
            </button>
          )}
        </Card>
      )}
      <DocumentPreviewModal
        documentId={previewModalOpen && document ? document.document_id : null}
        displayName={document?.display_name ?? undefined}
        fileName={
          document?.file_name || document?.extraction?.filename || "Uploaded document"
        }
        fileFormat={
          document?.storage_path?.split(".").pop()?.toUpperCase() || undefined
        }
        onClose={() => setPreviewModalOpen(false)}
      />
    </div>
  );
}
