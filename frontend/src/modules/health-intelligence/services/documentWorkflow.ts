export type MedicalDocumentType = "lab_report" | "prescription";

export interface ExtractedLabResult {
  test_name: string | null;
  parameter: string | null;
  result_value: string | null;
  unit: string | null;
  reference_range: string | null;
  report_date: string | null;
  evidence_text: string | null;
  needs_review: boolean;
  review_reason: string | null;
}

export interface ExtractedMedication {
  medicine_name: string | null;
  dosage: string | null;
  frequency: string | null;
  duration: string | null;
  instructions: string | null;
  evidence_text: string | null;
  needs_review: boolean;
  review_reason: string | null;
}

export interface StructuredDocumentExtraction {
  filename: string;
  document_type: MedicalDocumentType;
  extraction_status: "completed" | "needs_review";
  verification_status: "pending_user_confirmation" | "confirmed" | "rejected";
  total_pages: number;
  ocr_required: boolean;
  ocr_required_pages: number[];
  ocr_failed_pages: number[];
  extracted_fields: {
    lab_results: ExtractedLabResult[];
    medications: ExtractedMedication[];
  };
  warnings: string[];
}

export interface PersistedDocumentResponse {
  success: boolean;
  message: string;
  document_id: string;
  profile_id: string;
  storage_path: string;
  report_date?: string | null;
  extraction_status: "pending" | "pending_confirmation";
  extraction: StructuredDocumentExtraction | null;
}
export interface ConfirmedHealthRecordInput {
  test_name: string;
  value: number | null;
  unit: string | null;
  reference_min: number | null;
  reference_max: number | null;
  status: string | null;
}

export interface ConfirmDocumentResponse {
  success: boolean;
  document_id: string;
  status: "confirmed" | "already_confirmed";
  records_inserted: number;
}

export interface PrescriptionConfirmationResponse {
  success: boolean;
  document_id: string;
  status: "confirmed" | "already_confirmed";
  items_inserted: number;
}

export interface PrescriptionRejectionResponse {
  success: boolean;
  document_id: string;
  status: "rejected" | "already_rejected";
}

export interface SaveDocumentReportDateResponse {
  success: boolean;
  document_id: string;
  report_date: string;
}

export interface LabReviewDraft {
  key: string;
  test_name: string;
  source_value: string;
  value: string;
  unit: string;
  reference_range: string;
  reference_min: string;
  reference_max: string;
  status: string;
  evidence_text: string;
  needs_review: boolean;
  review_reason: string;
  excluded: boolean;
}

export interface UploadProgressEvent {
  loaded: number;
  total?: number;
}

export interface DocumentHttpTransport {
  post<T>(
    url: string,
    data?: unknown,
    config?: {
      headers?: Record<string, string>;
      timeout?: number;
      onUploadProgress?: (event: UploadProgressEvent) => void;
    },
  ): Promise<{ data: T }>;
}

export const MAX_DOCUMENT_BYTES = 10 * 1024 * 1024;
export const DOCUMENT_REQUEST_TIMEOUT_MS = 120_000;
export const HEALTH_INTELLIGENCE_QUERY_KEY = ["health-intelligence"] as const;

function isNullableString(value: unknown): value is string | null {
  return value === null || typeof value === "string";
}

function isIsoCalendarDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const parsed = new Date(`${value}T00:00:00.000Z`);
  return Number.isFinite(parsed.getTime()) && parsed.toISOString().slice(0, 10) === value;
}

function isStructuredExtraction(value: unknown): value is StructuredDocumentExtraction {
  if (typeof value !== "object" || value === null) return false;
  const extraction = value as Partial<StructuredDocumentExtraction>;
  const fields = extraction.extracted_fields;
  return (
    typeof extraction.filename === "string" &&
    (extraction.document_type === "lab_report" || extraction.document_type === "prescription") &&
    (extraction.extraction_status === "completed" || extraction.extraction_status === "needs_review") &&
    extraction.verification_status === "pending_user_confirmation" &&
    Number.isInteger(extraction.total_pages) && (extraction.total_pages ?? 0) > 0 &&
    typeof extraction.ocr_required === "boolean" &&
    Array.isArray(extraction.ocr_required_pages) &&
    Array.isArray(extraction.ocr_failed_pages) &&
    Array.isArray(extraction.warnings) && extraction.warnings.every((item) => typeof item === "string") &&
    typeof fields === "object" && fields !== null &&
    Array.isArray(fields.lab_results) && fields.lab_results.every((result) =>
      typeof result === "object" && result !== null &&
      isNullableString(result.test_name) && isNullableString(result.parameter) &&
      isNullableString(result.result_value) && isNullableString(result.unit) &&
      isNullableString(result.reference_range) && isNullableString(result.report_date) &&
      isNullableString(result.evidence_text) && typeof result.needs_review === "boolean" &&
      isNullableString(result.review_reason)
    ) &&
    Array.isArray(fields.medications) && fields.medications.every((medication) =>
      typeof medication === "object" && medication !== null &&
      isNullableString(medication.medicine_name) && isNullableString(medication.dosage) &&
      isNullableString(medication.frequency) && isNullableString(medication.duration) &&
      isNullableString(medication.instructions) && isNullableString(medication.evidence_text) &&
      typeof medication.needs_review === "boolean" && isNullableString(medication.review_reason)
    )
  );
}

function parsePlainNumber(value: string | null | undefined): number | null {
  const trimmed = value?.trim() ?? "";
  if (!trimmed || !/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$/.test(trimmed)) {
    return null;
  }
  const parsed = Number(trimmed);
  return Number.isFinite(parsed) ? parsed : null;
}

export function toLabReviewDrafts(
  extraction: StructuredDocumentExtraction,
): LabReviewDraft[] {
  return extraction.extracted_fields.lab_results.map((result, index) => {
    const sourceValue = result.result_value?.trim() ?? "";
    const numericValue = parsePlainNumber(sourceValue);
    return {
      key: `lab-result-${index}`,
      test_name: result.parameter?.trim() || result.test_name?.trim() || "",
      source_value: sourceValue,
      value: numericValue === null ? "" : String(numericValue),
      unit: result.unit?.trim() ?? "",
      reference_range: result.reference_range?.trim() ?? "",
      // Confirmation uses only values directly parsed from the extraction.
      reference_min: "",
      reference_max: "",
      status: "",
      evidence_text: result.evidence_text?.trim() ?? "",
      needs_review: result.needs_review,
      review_reason: result.review_reason?.trim() ?? "",
      excluded: false,
    };
  });
}

export function prescriptionHasConfirmableMedicationNames(
  extraction: StructuredDocumentExtraction,
): boolean {
  return (
    extraction.document_type === "prescription" &&
    extraction.extracted_fields.medications.length > 0 &&
    extraction.extracted_fields.medications.every(
      (medication) =>
        typeof medication.medicine_name === "string" &&
        medication.medicine_name.trim().length > 0,
    )
  );
}

export function toConfirmationRecords(drafts: LabReviewDraft[]): {
  records: ConfirmedHealthRecordInput[];
  error: string | null;
} {
  const included = drafts;
  if (included.length === 0) {
    return {
      records: [],
      error: "No extracted results are available to confirm.",
    };
  }

  const records: ConfirmedHealthRecordInput[] = [];
  for (const draft of included) {
    const testName = draft.test_name.trim();
    if (!testName) {
      return { records: [], error: "Every included result needs a test name." };
    }
    const valueText = draft.value.trim();
    const value = valueText ? parsePlainNumber(valueText) : null;
    if (valueText && value === null) {
      return {
        records: [],
        error:
          "An extracted result is not numeric and cannot be saved as a verified health record.",
      };
    }
    const minimumText = draft.reference_min.trim();
    const maximumText = draft.reference_max.trim();
    const referenceMin = minimumText ? parsePlainNumber(minimumText) : null;
    const referenceMax = maximumText ? parsePlainNumber(maximumText) : null;
    if (
      (minimumText && referenceMin === null) ||
      (maximumText && referenceMax === null)
    ) {
      return { records: [], error: "Extracted reference bounds are invalid." };
    }
    if (
      referenceMin !== null &&
      referenceMax !== null &&
      referenceMin > referenceMax
    ) {
      return {
        records: [],
        error: "Extracted reference minimum exceeds its maximum.",
      };
    }
    if (value === null && !draft.status.trim()) {
      return {
        records: [],
        error:
          "The extracted result has no numeric value and cannot be saved as a verified health record.",
      };
    }

    records.push({
      test_name: testName,
      value,
      unit: draft.unit.trim() || null,
      reference_min: referenceMin,
      reference_max: referenceMax,
      status: draft.status.trim() || null,
    });
  }
  return { records, error: null };
}

export function createDocumentWorkflow(http: DocumentHttpTransport) {
  const activeRetries = new Set<string>();
  const activePrescriptionConfirmations = new Set<string>();
  return {
    async upload(
      file: File,
      profileId: string,
      documentType: MedicalDocumentType,
      onProgress?: (progress: number) => void,
    ): Promise<PersistedDocumentResponse> {
      const extension = file.name.match(/\.[^.]+$/)?.[0].toLowerCase() ?? "";
      const expectedMime = extension === ".pdf" ? "application/pdf" : null;
      if (!expectedMime) {
        throw new Error("Choose a PDF file.");
      }
      if (file.size === 0) {
        throw new Error("The selected document is empty.");
      }
      if (file.size > MAX_DOCUMENT_BYTES) {
        throw new Error("Documents must be 10 MB or smaller.");
      }
      if (file.type && file.type.toLowerCase() !== expectedMime) {
        throw new Error("The selected file type does not match its extension.");
      }

      const documentFile = file.type
        ? file
        : new File([file], file.name, { type: expectedMime });
      const formData = new FormData();
      formData.append("profile_id", profileId);
      formData.append("document_type", documentType);
      formData.append("file", documentFile, documentFile.name);

      const { data } = await http.post<PersistedDocumentResponse>(
        "/documents",
        formData,
        {
          headers: { "Content-Type": "multipart/form-data" },
          timeout: DOCUMENT_REQUEST_TIMEOUT_MS,
          onUploadProgress: (event) => {
            if (event.total && event.total > 0) {
              onProgress?.(
                Math.min(100, Math.round((event.loaded / event.total) * 100)),
              );
            }
          },
        },
      );
      if (
        data?.success !== true ||
        !data.document_id ||
        !data.profile_id ||
        !["pending", "pending_confirmation"].includes(data.extraction_status) ||
        (data.extraction_status === "pending_confirmation" &&
          data.extraction?.verification_status !==
            "pending_user_confirmation") ||
        (data.extraction_status === "pending" && data.extraction !== null)
      ) {
        throw new Error("The backend returned an invalid document response.");
      }
      return data;
    },

    async retryExtraction(documentId: string): Promise<PersistedDocumentResponse> {
      if (!documentId.trim()) {
        throw new Error("A saved document ID is required to retry extraction.");
      }
      if (activeRetries.has(documentId)) {
        throw new Error("Extraction retry is already running for this document.");
      }
      activeRetries.add(documentId);
      try {
        const { data } = await http.post<PersistedDocumentResponse>(
          `/documents/${encodeURIComponent(documentId)}/retry-extraction`,
        );
        const validBase =
          data?.success === true &&
          data.document_id === documentId &&
          typeof data.profile_id === "string" && data.profile_id.length > 0 &&
          typeof data.storage_path === "string" && data.storage_path.length > 0 &&
          typeof data.message === "string";
        const validPending =
          data?.extraction_status === "pending" && data.extraction === null;
        const validExtracted =
          data?.extraction_status === "pending_confirmation" &&
          isStructuredExtraction(data.extraction);
        if (!validBase || (!validPending && !validExtracted)) {
          throw new Error("The backend returned an invalid retry response. The saved document is still available.");
        }
        return data;
      } finally {
        activeRetries.delete(documentId);
      }
    },

    async confirm(
      documentId: string,
      records: ConfirmedHealthRecordInput[],
    ): Promise<ConfirmDocumentResponse> {
      if (!records.length)
        throw new Error("Select at least one result to confirm.");
      const { data } = await http.post<ConfirmDocumentResponse>(
        `/documents/${encodeURIComponent(documentId)}/confirm`,
        { records },
      );
      if (
        data?.success !== true ||
        data.document_id !== documentId ||
        !["confirmed", "already_confirmed"].includes(data.status) ||
        !Number.isInteger(data.records_inserted)
      ) {
        throw new Error(
          "The backend did not confirm the document. Your records were not shown as saved.",
        );
      }
      if (
        data.status === "confirmed" &&
        data.records_inserted !== records.length
      ) {
        throw new Error(
          "The backend confirmation count did not match the reviewed records. Refresh before continuing.",
        );
      }
      return data;
    },

    async confirmPrescription(
      documentId: string,
    ): Promise<PrescriptionConfirmationResponse> {
      if (activePrescriptionConfirmations.has(documentId)) {
        throw new Error("Prescription confirmation is already running for this document.");
      }
      activePrescriptionConfirmations.add(documentId);
      try {
        const { data } = await http.post<PrescriptionConfirmationResponse>(
          `/documents/${encodeURIComponent(documentId)}/prescription/confirm`,
        );
        if (
          data?.success !== true ||
          data.document_id !== documentId ||
          !["confirmed", "already_confirmed"].includes(data.status) ||
          !Number.isInteger(data.items_inserted) ||
          data.items_inserted < 0 ||
          (data.status === "confirmed" && data.items_inserted < 1) ||
          (data.status === "already_confirmed" && data.items_inserted !== 0)
        ) {
          throw new Error(
            "The backend did not confirm the prescription. No medication records were shown as saved.",
          );
        }
        return data;
      } finally {
        activePrescriptionConfirmations.delete(documentId);
      }
    },

    async rejectPrescription(
      documentId: string,
    ): Promise<PrescriptionRejectionResponse> {
      const { data } = await http.post<PrescriptionRejectionResponse>(
        `/documents/${encodeURIComponent(documentId)}/prescription/reject`,
      );
      if (
        data?.success !== true ||
        data.document_id !== documentId ||
        !["rejected", "already_rejected"].includes(data.status)
      ) {
        throw new Error("The backend did not persist prescription rejection.");
      }
      return data;
    },

    async saveReportDate(
      documentId: string,
      reportDate: string,
    ): Promise<SaveDocumentReportDateResponse> {
      if (!isIsoCalendarDate(reportDate)) {
        throw new Error("Choose a valid report date before saving.");
      }
      const { data } = await http.post<SaveDocumentReportDateResponse>(
        `/documents/${encodeURIComponent(documentId)}/report-date`,
        { report_date: reportDate },
      );
      if (
        data?.success !== true ||
        data.document_id !== documentId ||
        data.report_date !== reportDate
      ) {
        throw new Error("The report date was not saved.");
      }
      return data;
    },
  };
}

export async function refreshHealthIntelligence(queryClient: {
  invalidateQueries: (options: {
    queryKey: readonly string[];
  }) => Promise<unknown>;
}): Promise<void> {
  await queryClient.invalidateQueries({
    queryKey: HEALTH_INTELLIGENCE_QUERY_KEY,
  });
}
