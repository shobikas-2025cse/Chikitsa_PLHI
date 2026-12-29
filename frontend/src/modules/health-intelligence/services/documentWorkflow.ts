export type MedicalDocumentType = "lab_report" | "prescription";

export interface ExtractedLabResult {
  test_name: string | null;
  parameter: string | null;
  result_value: string | null;
  unit: string | null;
  reference_range: string | null;
  reference_min?: number | null;
  reference_max?: number | null;
  flag?: string | null;
  normalization_warning?: string | null;
  excluded?: boolean;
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
  patient_name?: string | null;
  provider_name?: string | null;
  report_category?: string | null;
  report_date?: string | null;
  display_name?: string | null;
  warnings: string[];
}

export interface PersistedDocumentResponse {
  success: boolean;
  message: string;
  document_id: string;
  profile_id: string;
  storage_path: string;
  file_name?: string | null;
  display_name?: string | null;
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
  pending_excluded_count?: number;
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
  source_index: number;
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
  normalization_warning: string;
  excluded: boolean;
}

export interface LabReviewCorrectionPayload {
  test_name: string;
  value: number | null;
  unit: string | null;
  reference_range: string | null;
  reference_min: number | null;
  reference_max: number | null;
  status: string | null;
  excluded: boolean;
  source_index: number;
}

export interface DraftValidationSummary {
  valueError: string | null;
  hasInvalidValue: boolean;
  hasUnavailableValue: boolean;
  hasMissingUnit: boolean;
  hasMissingReferenceRange: boolean;
  hasNormalizationWarning: boolean;
  isValidForConfirmation: boolean;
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
export const SUPPORTED_DOCUMENT_ACCEPT =
  "application/pdf,.pdf,image/jpeg,.jpg,.jpeg,image/png,.png";

interface DocumentFormatSpec {
  canonicalMime: "application/pdf" | "image/jpeg" | "image/png";
  allowedMimes: ReadonlySet<string>;
  label: "PDF" | "JPG" | "JPEG" | "PNG";
  isImage: boolean;
}

const SUPPORTED_DOCUMENT_FORMATS: Record<string, DocumentFormatSpec> = {
  ".pdf": {
    canonicalMime: "application/pdf",
    allowedMimes: new Set(["application/pdf"]),
    label: "PDF",
    isImage: false,
  },
  ".jpg": {
    canonicalMime: "image/jpeg",
    allowedMimes: new Set(["image/jpeg", "image/jpg", "image/pjpeg"]),
    label: "JPG",
    isImage: true,
  },
  ".jpeg": {
    canonicalMime: "image/jpeg",
    allowedMimes: new Set(["image/jpeg", "image/jpg", "image/pjpeg"]),
    label: "JPEG",
    isImage: true,
  },
  ".png": {
    canonicalMime: "image/png",
    allowedMimes: new Set(["image/png"]),
    label: "PNG",
    isImage: true,
  },
};

export interface ValidatedDocumentFile {
  extension: string;
  canonicalMime: DocumentFormatSpec["canonicalMime"];
  label: DocumentFormatSpec["label"];
  isImage: boolean;
}

export function validateSelectedDocumentFile(file: File): ValidatedDocumentFile {
  const extension = file.name.match(/\.[^.]+$/)?.[0].toLowerCase() ?? "";
  const spec = SUPPORTED_DOCUMENT_FORMATS[extension];
  if (!spec) {
    throw new Error("Choose a PDF, JPG, JPEG, or PNG file.");
  }
  if (file.size === 0) {
    throw new Error("The selected document is empty.");
  }
  if (file.size > MAX_DOCUMENT_BYTES) {
    throw new Error("Documents must be 10 MB or smaller.");
  }
  const normalizedMime = file.type.split(";")[0].trim().toLowerCase();
  if (normalizedMime && !spec.allowedMimes.has(normalizedMime)) {
    throw new Error("The selected file type does not match its extension.");
  }
  return {
    extension,
    canonicalMime: spec.canonicalMime,
    label: spec.label,
    isImage: spec.isImage,
  };
}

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

const TEXTUAL_FINDINGS: Record<string, string> = {
  negative: "Negative",
  "not present": "Not Present",
  absent: "Absent",
  nil: "Nil",
  "non-reactive": "Non-Reactive",
  "non reactive": "Non-Reactive",
  positive: "Positive",
  present: "Present",
  reactive: "Reactive",
  trace: "Trace",
  normal: "Normal",
  detected: "Detected",
  "not detected": "Not Detected",
  "within normal limits": "Within Normal Limits",
  "within normal limit": "Within Normal Limits",
  "straw-yellow": "Straw-Yellow",
  "straw yellow": "Straw-Yellow",
  "pale yellow": "Pale Yellow",
  yellow: "Yellow",
  amber: "Amber",
  clear: "Clear",
  turbid: "Turbid",
  occasional: "Occasional",
  few: "Few",
  moderate: "Moderate",
  many: "Many",
};

const HYPHEN_ABSENT = /^[-–—]+$/;
const RANGE_READING = /^(\d+(?:\.\d+)?)\s*[-–—]\s*(\d+(?:\.\d+)?)$/;

export function parsePlainNumber(value: string | number | null | undefined): number | null {
  if (typeof value === "number") {
    return Number.isFinite(value) ? value : null;
  }
  const trimmed = value?.trim() ?? "";
  if (!trimmed || !/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$/.test(trimmed)) {
    return null;
  }
  const parsed = Number(trimmed);
  return Number.isFinite(parsed) ? parsed : null;
}

function normalizeFlagToken(raw: string | undefined): string {
  if (!raw) return "";
  const upper = raw.trim().toUpperCase();
  if (upper === "H" || upper === "HIGH") return "H";
  if (upper === "L" || upper === "LOW") return "L";
  return raw.trim();
}

function parseReferenceRangeText(rawRange: string): { min: string; max: string } {
  const cleaned = rawRange.trim();
  if (!cleaned) return { min: "", max: "" };
  const between = cleaned.match(
    /^\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*(?:-|–|—|to)\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*$/i,
  );
  if (between) {
    const low = parsePlainNumber(between[1]);
    const high = parsePlainNumber(between[2]);
    if (low !== null && high !== null && low <= high) {
      return { min: String(low), max: String(high) };
    }
  }
  const upper = cleaned.match(/^\s*(?:<=|≤|<)\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*$/);
  if (upper) {
    const high = parsePlainNumber(upper[1]);
    if (high !== null) return { min: "", max: String(high) };
  }
  const lower = cleaned.match(/^\s*(?:>=|≥|>)\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*$/);
  if (lower) {
    const low = parsePlainNumber(lower[1]);
    if (low !== null) return { min: String(low), max: "" };
  }
  return { min: "", max: "" };
}

export function toLabReviewDrafts(
  extraction: StructuredDocumentExtraction,
): LabReviewDraft[] {
  return extraction.extracted_fields.lab_results.map((result, index) => {
    const sourceValue =
      typeof result.result_value === "number"
        ? String(result.result_value)
        : (result.result_value?.trim() ?? "");
    let unit = result.unit?.trim() ?? "";
    let flag = result.flag?.trim() ?? "";
    const warnings: string[] = [];
    if (result.normalization_warning?.trim()) {
      warnings.push(result.normalization_warning.trim());
    }

    if (/^0\s*%$/.test(unit)) {
      unit = "%";
      warnings.push("OCR unit '0%' was normalized to '%'; please verify against the original report.");
    }

    let numericValue = parsePlainNumber(sourceValue);
    if (numericValue === null && sourceValue && !HYPHEN_ABSENT.test(sourceValue)) {
      const normalizedSpaces = sourceValue.replace(/\s+/g, " ").trim();
      if (/^0\s*%$/.test(normalizedSpaces)) {
        numericValue = 0;
        if (!unit) unit = "%";
        warnings.push("Ambiguous value '0%' was interpreted as 0 %; verify against the original report.");
      } else {
        const trailingMatch = normalizedSpaces.match(
          /^([+-]?(?:\d+(?:\.\d*)?|\.\d+))(?:\s+[([]?(H|L|High|Low)[)\]]?)?(?:\s+(0\s*%|%))?$/i,
        );
        const leadingMatch = normalizedSpaces.match(
          /^[([]?(H|L)[)\]]?\s+([+-]?(?:\d+(?:\.\d*)?|\.\d+))(?:\s+(0\s*%|%))?$/i,
        );
        if (trailingMatch && (trailingMatch[2] || trailingMatch[3])) {
          numericValue = parsePlainNumber(trailingMatch[1]);
          if (trailingMatch[2] && !flag) {
            flag = normalizeFlagToken(trailingMatch[2]);
            warnings.push(`Separated flag '${flag}' from numeric value.`);
          }
          if (trailingMatch[3]) {
            const matchedUnit = trailingMatch[3].trim();
            if (!unit) unit = /^0\s*%$/.test(matchedUnit) ? "%" : matchedUnit;
            if (/^0\s*%$/.test(matchedUnit)) {
              warnings.push("OCR unit '0%' was normalized to '%'; please verify against the original report.");
            }
          }
        } else if (leadingMatch) {
          numericValue = parsePlainNumber(leadingMatch[2]);
          if (!flag) {
            flag = normalizeFlagToken(leadingMatch[1]);
            warnings.push(`Separated flag '${flag}' from numeric value.`);
          }
          if (leadingMatch[3]) {
            const matchedUnit = leadingMatch[3].trim();
            if (!unit) unit = /^0\s*%$/.test(matchedUnit) ? "%" : matchedUnit;
            if (/^0\s*%$/.test(matchedUnit)) {
              warnings.push("OCR unit '0%' was normalized to '%'; please verify against the original report.");
            }
          }
        } else if (/^[+-]?\d{1,3}(?:,\d{3})+$/.test(normalizedSpaces)) {
          numericValue = parsePlainNumber(normalizedSpaces.replace(/,/g, ""));
          warnings.push(`Removed thousands separator from '${normalizedSpaces}'; verify numeric value.`);
        } else {
          const textual = TEXTUAL_FINDINGS[normalizedSpaces.toLowerCase()];
          const rangeMatch = RANGE_READING.exec(normalizedSpaces);
          if (textual && !flag) {
            flag = textual;
          } else if (rangeMatch && !flag) {
            flag = `${rangeMatch[1]} - ${rangeMatch[2]}`;
          }
        }
      }
    }

    const referenceRange = result.reference_range?.trim() ?? "";
    const parsedBounds = parseReferenceRangeText(referenceRange);
    const refMin =
      result.reference_min !== undefined && result.reference_min !== null
        ? String(result.reference_min)
        : parsedBounds.min;
    const refMax =
      result.reference_max !== undefined && result.reference_max !== null
        ? String(result.reference_max)
        : parsedBounds.max;

    const genuinelyAbsent =
      numericValue === null &&
      !flag &&
      (!sourceValue || HYPHEN_ABSENT.test(sourceValue));
    const dedupedWarning = Array.from(new Set(warnings)).join(" ");
    return {
      key: `lab-result-${index}`,
      source_index: index,
      test_name: result.parameter?.trim() || result.test_name?.trim() || "",
      source_value: sourceValue,
      value: numericValue === null ? "" : String(numericValue),
      unit,
      reference_range: referenceRange,
      reference_min: refMin,
      reference_max: refMax,
      status: flag,
      evidence_text: result.evidence_text?.trim() ?? "",
      needs_review: Boolean(result.needs_review || dedupedWarning),
      review_reason: result.review_reason?.trim() || dedupedWarning,
      normalization_warning: dedupedWarning,
      excluded: Boolean(result.excluded) || genuinelyAbsent,
    };
  });
}

export function classifyDraftValidation(draft: LabReviewDraft): DraftValidationSummary {
  const testName = draft.test_name.trim();
  const valueText = draft.value.trim();
  const statusText = draft.status.trim();
  const parsedValue = valueText ? parsePlainNumber(valueText) : null;
  const minText = draft.reference_min.trim();
  const maxText = draft.reference_max.trim();
  const parsedMin = minText ? parsePlainNumber(minText) : null;
  const parsedMax = maxText ? parsePlainNumber(maxText) : null;

  let valueError: string | null = null;
  if (!testName) {
    valueError = "Test name is required.";
  } else if (valueText && parsedValue === null) {
    valueError = `Value '${valueText}' is not a valid number.`;
  } else if (parsedValue === null && !statusText) {
    valueError = "Enter a valid numeric value or textual status (e.g. Negative), or leave unchecked as pending.";
  } else if ((minText && parsedMin === null) || (maxText && parsedMax === null)) {
    valueError = "Reference min/max must be valid numbers.";
  } else if (parsedMin !== null && parsedMax !== null && parsedMin > parsedMax) {
    valueError = "Reference minimum cannot exceed maximum.";
  }

  const isUnavailable = !valueText && !statusText;
  return {
    valueError,
    hasInvalidValue: Boolean(valueError),
    hasUnavailableValue: isUnavailable,
    hasMissingUnit: !draft.unit.trim(),
    hasMissingReferenceRange:
      !draft.reference_min.trim() &&
      !draft.reference_max.trim() &&
      !draft.reference_range.trim(),
    hasNormalizationWarning: Boolean(draft.normalization_warning.trim()),
    isValidForConfirmation: !valueError,
  };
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
  excludedCount: number;
} {
  if (drafts.length === 0) {
    return {
      records: [],
      error: "No extracted results are available to confirm.",
      excludedCount: 0,
    };
  }

  const included = drafts.filter((draft) => !draft.excluded);
  const excludedCount = drafts.length - included.length;
  if (included.length === 0) {
    return {
      records: [],
      error: "Include at least one valid laboratory result to confirm.",
      excludedCount,
    };
  }

  const records: ConfirmedHealthRecordInput[] = [];
  for (const draft of included) {
    const validation = classifyDraftValidation(draft);
    const label = draft.test_name.trim() || `Result ${draft.source_index + 1}`;
    if (validation.valueError) {
      return {
        records: [],
        error: `${label}: ${validation.valueError}`,
        excludedCount,
      };
    }

    const valueText = draft.value.trim();
    const value = valueText ? parsePlainNumber(valueText) : null;
    const minimumText = draft.reference_min.trim();
    const maximumText = draft.reference_max.trim();
    const referenceMin = minimumText ? parsePlainNumber(minimumText) : null;
    const referenceMax = maximumText ? parsePlainNumber(maximumText) : null;

    records.push({
      test_name: draft.test_name.trim(),
      value,
      unit: draft.unit.trim() || null,
      reference_min: referenceMin,
      reference_max: referenceMax,
      status: draft.status.trim() || null,
    });
  }
  return { records, error: null, excludedCount };
}

export function toLabReviewCorrectionsPayload(
  drafts: LabReviewDraft[],
): LabReviewCorrectionPayload[] {
  return drafts.map((draft) => {
    const valueText = draft.value.trim();
    const minText = draft.reference_min.trim();
    const maxText = draft.reference_max.trim();
    const value = valueText ? parsePlainNumber(valueText) : null;
    const referenceMin = minText ? parsePlainNumber(minText) : null;
    const referenceMax = maxText ? parsePlainNumber(maxText) : null;
    return {
      test_name: draft.test_name.trim() || `Result ${draft.source_index + 1}`,
      value,
      unit: draft.unit.trim() || null,
      reference_range: draft.reference_range.trim() || null,
      reference_min: referenceMin,
      reference_max: referenceMax,
      status: draft.status.trim() || null,
      excluded: draft.excluded,
      source_index: draft.source_index,
    };
  });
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
      const validated = validateSelectedDocumentFile(file);
      const normalizedMime = file.type.split(";")[0].trim().toLowerCase();
      const documentFile =
        normalizedMime === validated.canonicalMime
          ? file
          : new File([file], file.name, { type: validated.canonicalMime });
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
          undefined,
          { timeout: DOCUMENT_REQUEST_TIMEOUT_MS },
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
