import { useMemo, useState, type ChangeEvent } from "react";
import { Link } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  CheckCircle2,
  FileUp,
  LoaderCircle,
  RotateCcw,
} from "lucide-react";
import { useAuth } from "../../../auth";
import { Card, PageHeader } from "../../../components";
import { useDocumentTitle } from "../../../hooks/useDocumentTitle";
import {
  createOwnedHealthProfile,
  listOwnedHealthProfiles,
  type HealthProfileOption,
} from "../services/healthProfiles";
import {
  HEALTH_INTELLIGENCE_QUERY_KEY,
  prescriptionHasConfirmableMedicationNames,
  refreshHealthIntelligence,
  toConfirmationRecords,
  toLabReviewDrafts,
  type LabReviewDraft,
  type MedicalDocumentType,
  type PersistedDocumentResponse,
} from "../services/documentWorkflow";
import { documentWorkflow } from "../services/documentService";

const fieldClass =
  "mt-1 w-full rounded-lg border border-[#D8E0DA] bg-white px-3 py-2 text-sm text-[#283A35]";
const labelClass = "block text-xs font-semibold text-[#52645C]";

function safeError(error: unknown, fallback: string): string {
  if (error && typeof error === "object" && "status" in error) {
    const messages: Record<number, string> = {
      400: "The document details were not accepted. Check the file and try again.",
      401: "Your session has expired. Sign in again to continue.",
      403: "You do not have permission to access this health profile or document.",
      404: "The selected health profile or document is no longer available. Refresh and try again.",
      413: "This document is larger than the 10 MB upload limit.",
      422: "This document is no longer awaiting review or its stored extraction is invalid.",
      502: "Document extraction or persistence failed. No confirmation was reported.",
      503: "The extraction service is temporarily unavailable. Your original document remains saved; retry again later.",
      504: "Document processing timed out. Your original document remains saved; retry extraction again later.",
    };
    if (typeof error.status === "number")
      return messages[error.status] ?? fallback;
  }
  // Workflow errors are fixed client-authored validation messages. Unknown
  // backend/network error text is intentionally not displayed.
  if (error instanceof Error && error.message) return error.message;
  return fallback;
}

export function DocumentIntakePage() {
  useDocumentTitle("Upload Medical Document");
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [selectedProfileId, setSelectedProfileId] = useState("");
  const [documentType, setDocumentType] =
    useState<MedicalDocumentType>("lab_report");
  const [file, setFile] = useState<File | null>(null);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [processing, setProcessing] = useState(false);
  const [retrying, setRetrying] = useState(false);
  const [document, setDocument] = useState<PersistedDocumentResponse | null>(
    null,
  );
  const [drafts, setDrafts] = useState<LabReviewDraft[]>([]);
  const [reviewConfirmed, setReviewConfirmed] = useState(false);
  const [reportDate, setReportDate] = useState("");
  const [savingReportDate, setSavingReportDate] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");
  const [successMessage, setSuccessMessage] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const profilesQuery = useQuery({
    queryKey: [...HEALTH_INTELLIGENCE_QUERY_KEY, "profiles", user?.id],
    queryFn: () => listOwnedHealthProfiles(user!.id),
    enabled: Boolean(user?.id),
  });
  const profiles = profilesQuery.data ?? [];
  const effectiveProfileId = selectedProfileId || profiles[0]?.id || "";
  const fullName =
    typeof user?.user_metadata?.full_name === "string"
      ? user.user_metadata.full_name.trim()
      : "";
  const reviewValidation = useMemo(
    () => toConfirmationRecords(drafts),
    [drafts],
  );
  const prescriptionConfirmable = Boolean(
    document?.extraction &&
      prescriptionHasConfirmableMedicationNames(document.extraction),
  );

  const handleCreateProfile = async () => {
    if (!user?.id) return;
    setErrorMessage("");
    try {
      const created = await createOwnedHealthProfile(user.id, fullName);
      await queryClient.invalidateQueries({
        queryKey: [...HEALTH_INTELLIGENCE_QUERY_KEY, "profiles", user.id],
      });
      setSelectedProfileId(created.id);
    } catch (error) {
      setErrorMessage(
        safeError(error, "Could not create your health profile."),
      );
    }
  };

  const handleFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    setFile(event.target.files?.[0] ?? null);
    setDocument(null);
    setDrafts([]);
    setSuccessMessage("");
    setReviewConfirmed(false);
    setReportDate("");
    setErrorMessage("");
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
      setReportDate(result.report_date ?? "");

      setDrafts(result.extraction ? toLabReviewDrafts(result.extraction) : []);

      setReviewConfirmed(false);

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
      setReportDate(result.report_date ?? "");
      setDrafts(result.extraction ? toLabReviewDrafts(result.extraction) : []);
      setReviewConfirmed(false);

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
        const result = await documentWorkflow.confirm(
          document.document_id,
          reviewValidation.records,
        );

        await refreshHealthIntelligence(queryClient);

        setSuccessMessage(
          result.status === "already_confirmed"
            ? "This document was already confirmed. Your dashboard has been refreshed."
            : `Confirmed. ${result.records_inserted} health record${result.records_inserted === 1 ? "" : "s"} saved and your dashboard refreshed.`,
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
        subtitle="Upload a PDF and review extracted results. Confirmation saves the extracted values as verified health records."
        actions={
          <Link
            to="/health"
            className="text-sm font-semibold text-[#3F806F] hover:underline"
          >
            Back to dashboard
          </Link>
        }
      />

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

      {!hasReview && (
        <Card>
          <h2 className="text-base font-semibold">Upload a medical document</h2>
          <p className="mt-1 text-sm text-[#78847E]">
            PDF up to 10 MB. OCR and configured Gemini extraction run on the
            authenticated backend.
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
                accept="application/pdf,.pdf"
                onChange={handleFileChange}
              />
            </label>
          </div>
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
            <h2 className="text-base font-semibold">
              Document saved successfully
            </h2>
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

          <button
            type="button"
            onClick={() => void handleRetryExtraction()}
            disabled={retrying}
            className="mt-4 inline-flex items-center gap-2 rounded-lg bg-[#3F806F] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#356c5e] disabled:cursor-not-allowed disabled:opacity-50"
          >
            {retrying ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <RotateCcw className="h-4 w-4" />}
            {retrying ? "Retrying extraction..." : "Retry extraction"}
          </button>

          <button
            type="button"
            onClick={() => {
              setDocument(null);
              setDrafts([]);
              setFile(null);
              setReviewConfirmed(false);
              setSuccessMessage("");
              setErrorMessage("");
            }}
            disabled={retrying}
            className="ml-4 mt-4 text-sm font-medium text-[#52645C] hover:text-[#283A35] disabled:opacity-50"
          >
            Close
          </button>
        </Card>
      )}

      {/* Normal extracted information review */}
      {document?.extraction && (
        <Card>
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold">
                Review extracted information
              </h2>
              <p className="mt-1 text-sm text-[#78847E]">
                {document.extraction.filename} ·{" "}
                {document.extraction.total_pages} page(s) ·{" "}
                {document.extraction.extraction_status.replace("_", " ")}
              </p>
            </div>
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
              {drafts.map((draft, index) => (
                <fieldset
                  key={draft.key}
                  className="rounded-lg border border-[#D4E4DC] p-4"
                >
                  <legend className="px-1 text-sm font-semibold">
                    Result {index + 1}
                  </legend>
                  <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                    <div>
                      <span className={labelClass}>Test name</span>
                      <p className="mt-1 text-sm">
                        {draft.test_name || "Not extracted"}
                      </p>
                    </div>
                    <div>
                      <span className={labelClass}>Extracted value</span>
                      <p className="mt-1 text-sm">
                        {draft.source_value || "Not extracted"}
                        {draft.unit ? ` ${draft.unit}` : ""}
                      </p>
                    </div>
                    <div>
                      <span className={labelClass}>Reference range</span>
                      <p className="mt-1 text-sm">
                        {draft.reference_range || "Not extracted"}
                      </p>
                    </div>
                  </div>
                  {draft.evidence_text && (
                    <p className="mt-3 rounded bg-[#F7F8F4] p-2 text-xs text-[#52645C]">
                      Source text: {draft.evidence_text}
                    </p>
                  )}
                  {draft.needs_review && (
                    <p className="mt-2 text-xs text-amber-800">
                      Needs attention:{" "}
                      {draft.review_reason ||
                        "Please check this result against the source document."}
                    </p>
                  )}
                </fieldset>
              ))}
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
                setReviewConfirmed(false);
                setErrorMessage("");
                setSuccessMessage(
                  "Review closed. The document remains pending and no records were saved.",
                );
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
                setReviewConfirmed(false);
                setErrorMessage("");
              }}
              className="mt-4 inline-flex items-center gap-2 text-sm font-medium text-[#52645C] hover:text-[#283A35]"
            >
              <RotateCcw className="h-4 w-4" />
              Close review
            </button>
          )}
        </Card>
      )}
    </div>
  );
}
