import test from "node:test";
import assert from "node:assert/strict";
import {
  createDocumentWorkflow,
  prescriptionHasConfirmableMedicationNames,
  refreshHealthIntelligence,
  toConfirmationRecords,
  toLabReviewDrafts,
} from "../src/modules/health-intelligence/services/documentWorkflow.ts";
import { prescriptionComparisonEmptyMessage } from "../src/modules/health-intelligence/services/prescriptionComparisonUtils.ts";

const extraction = {
  filename: "synthetic-report.pdf",
  document_type: "lab_report",
  extraction_status: "completed",
  verification_status: "pending_user_confirmation",
  total_pages: 1,
  ocr_required: false,
  ocr_required_pages: [],
  ocr_failed_pages: [],
  extracted_fields: {
    lab_results: [
      {
        test_name: "Complete blood count",
        parameter: "Hemoglobin",
        result_value: "13.4",
        unit: "g/dL",
        reference_range: "12-16",
        report_date: null,
        evidence_text: "Hemoglobin 13.4 g/dL",
        needs_review: false,
        review_reason: null,
      },
    ],
    medications: [],
  },
  warnings: [],
};

const uploadResponse = {
  success: true,
  message: "Document uploaded and extracted; confirmation is required",
  document_id: "doc-123",
  profile_id: "profile-123",
  storage_path: "user-123/doc-123.pdf",
  extraction_status: "pending_confirmation",
  extraction,
};

const pendingDocumentResponse = {
  success: true,
  message: "PDF saved successfully; extraction is pending.",
  document_id: "retry-doc",
  profile_id: "profile-123",
  storage_path: "user-123/retry-doc.pdf",
  extraction_status: "pending",
  extraction: null,
};

const pendingLabRetryResponse = {
  ...pendingDocumentResponse,
  message: "Extraction completed; review is required.",
  extraction_status: "pending_confirmation",
  extraction: { ...extraction, filename: "retried-report.pdf" },
};

const pendingPrescriptionRetryResponse = {
  ...pendingDocumentResponse,
  message: "Prescription extraction completed; review is required.",
  extraction_status: "pending_confirmation",
  extraction: {
    ...extraction,
    filename: "retried-prescription.pdf",
    document_type: "prescription",
    extracted_fields: {
      lab_results: [],
      medications: [{
        medicine_name: "FICTIONAL_MEDICINE",
        dosage: "FICTIONAL_DOSAGE",
        frequency: "FICTIONAL_FREQUENCY",
        duration: "FICTIONAL_DURATION",
        instructions: "FICTIONAL_INSTRUCTIONS",
        evidence_text: "FICTIONAL_SOURCE_TEXT",
        needs_review: false,
        review_reason: null,
      }],
    },
  },
};

test("upload sends authenticated workflow multipart contract and returns pending review", async () => {
  let request;
  const workflow = createDocumentWorkflow({
    async post(url, data, config) {
      request = { url, data, config };
      config.onUploadProgress({ loaded: 25, total: 50 });
      return { data: uploadResponse };
    },
  });
  const progress = [];
  const file = new File(["%PDF-1.4 synthetic"], "synthetic-report.pdf", {
    type: "application/pdf",
  });
  const result = await workflow.upload(
    file,
    "profile-123",
    "lab_report",
    (value) => progress.push(value),
  );

  assert.equal(request.url, "/documents");
  assert.equal(request.config.timeout, 120_000);
  assert.match(request.config.headers["Content-Type"], /multipart\/form-data/);
  assert.equal(request.data.get("profile_id"), "profile-123");
  assert.equal(request.data.get("document_type"), "lab_report");
  assert.equal(request.data.get("file").name, "synthetic-report.pdf");
  assert.deepEqual(progress, [50]);
  assert.equal(
    result.extraction.verification_status,
    "pending_user_confirmation",
  );
});

test("upload rejects non-PDF, invalid MIME type, and files larger than 10 MB before request", async () => {
  let calls = 0;
  const workflow = createDocumentWorkflow({
    post: async () => {
      calls += 1;
      return { data: uploadResponse };
    },
  });
  await assert.rejects(
    workflow.upload(
      new File(["x"], "notes.txt", { type: "text/plain" }),
      "p",
      "lab_report",
    ),
    /PDF/,
  );
  await assert.rejects(
    workflow.upload(
      new File(["%PDF"], "report.pdf", { type: "text/plain" }),
      "p",
      "lab_report",
    ),
    /match its extension/,
  );
  const oversized = new File(
    [new Uint8Array(10 * 1024 * 1024 + 1)],
    "large.pdf",
    { type: "application/pdf" },
  );
  await assert.rejects(workflow.upload(oversized, "p", "lab_report"), /10 MB/);
  assert.equal(calls, 0);
});

test("read-only review builds confirmation data from extracted values only", () => {
  const drafts = toLabReviewDrafts(extraction);
  assert.equal(drafts[0].test_name, "Hemoglobin");
  assert.equal(drafts[0].value, "13.4");
  const payload = toConfirmationRecords(drafts);
  assert.equal(payload.error, null);
  assert.deepEqual(payload.records[0], {
    test_name: "Hemoglobin",
    value: 13.4,
    unit: "g/dL",
    reference_min: null,
    reference_max: null,
    status: null,
  });
  assert.equal("verified" in payload.records[0], false);
});

test("prescription with missing extracted medicine name is reviewed but cannot be confirmed", () => {
  const prescription = {
    ...extraction,
    document_type: "prescription",
    extracted_fields: {
      lab_results: [],
      medications: [{ ...extraction.extracted_fields.lab_results[0], medicine_name: null }],
    },
  };
  assert.equal(prescriptionHasConfirmableMedicationNames(prescription), false);
  prescription.extracted_fields.medications[0].medicine_name = "FICTIONAL_MEDICINE";
  assert.equal(prescriptionHasConfirmableMedicationNames(prescription), true);
});

test("upload rejects image documents before making a request", async () => {
  let calls = 0;
  const workflow = createDocumentWorkflow({
    post: async () => {
      calls += 1;
      return { data: uploadResponse };
    },
  });
  await assert.rejects(
    workflow.upload(
      new File(["image"], "scan.png", { type: "image/png" }),
      "p",
      "prescription",
    ),
    /PDF/,
  );
  assert.equal(calls, 0);
});

test("retry extraction returns lab extraction for the same saved document without reupload", async () => {
  let request;
  const workflow = createDocumentWorkflow({
    async post(url, data) {
      request = { url, data };
      return { data: { ...pendingLabRetryResponse, document_id: "retry/doc" } };
    },
  });
  const result = await workflow.retryExtraction("retry/doc");
  assert.deepEqual(request, {
    url: "/documents/retry%2Fdoc/retry-extraction",
    data: undefined,
  });
  assert.equal(result.document_id, "retry/doc");
  assert.equal(result.extraction_status, "pending_confirmation");
  assert.equal(toLabReviewDrafts(result.extraction)[0].test_name, "Hemoglobin");
});

test("retry extraction returns prescription medication data to the existing prescription review", async () => {
  const workflow = createDocumentWorkflow({
    post: async () => ({ data: pendingPrescriptionRetryResponse }),
  });
  const result = await workflow.retryExtraction("retry-doc");
  assert.equal(result.extraction.document_type, "prescription");
  assert.equal(result.extraction.extracted_fields.medications[0].medicine_name, "FICTIONAL_MEDICINE");
  assert.deepEqual(toLabReviewDrafts(result.extraction), []);
});

test("initial prescription extraction can be reviewed then confirmed by saved document ID", async () => {
  const calls = [];
  const workflow = createDocumentWorkflow({
    async post(url, data) {
      calls.push({ url, data });
      if (url === "/documents") return { data: pendingPrescriptionRetryResponse };
      return { data: {
        success: true,
        document_id: "retry-doc",
        status: "confirmed",
        items_inserted: 1,
      } };
    },
  });
  const uploaded = await workflow.upload(
    new File(["%PDF-1.4 synthetic"], "fictional-prescription.pdf", { type: "application/pdf" }),
    "profile-123",
    "prescription",
  );
  assert.equal(uploaded.extraction_status, "pending_confirmation");
  assert.equal((await workflow.confirmPrescription(uploaded.document_id)).status, "confirmed");
  assert.deepEqual(calls.map(({ url }) => url), [
    "/documents",
    "/documents/retry-doc/prescription/confirm",
  ]);
});

test("retried prescription extraction uses the same saved ID for confirmation", async () => {
  const calls = [];
  const workflow = createDocumentWorkflow({
    async post(url, data) {
      calls.push({ url, data });
      if (url.endsWith("/retry-extraction")) return { data: pendingPrescriptionRetryResponse };
      return { data: {
        success: true,
        document_id: "retry-doc",
        status: "confirmed",
        items_inserted: 1,
      } };
    },
  });
  const retried = await workflow.retryExtraction("retry-doc");
  assert.equal((await workflow.confirmPrescription(retried.document_id)).status, "confirmed");
  assert.deepEqual(calls.map(({ url }) => url), [
    "/documents/retry-doc/retry-extraction",
    "/documents/retry-doc/prescription/confirm",
  ]);
  assert.equal(calls[0].data, undefined);
  assert.equal(calls[1].data, undefined);
});

test("retry can return pending with null extraction and be retried after a server failure", async () => {
  let attempts = 0;
  const workflow = createDocumentWorkflow({
    async post() {
      attempts += 1;
      if (attempts === 1) throw { status: 503, message: "unavailable" };
      return { data: pendingDocumentResponse };
    },
  });
  const savedDocument = pendingDocumentResponse;
  await assert.rejects(workflow.retryExtraction(savedDocument.document_id), (error) => error.status === 503);
  assert.equal(savedDocument.document_id, "retry-doc");
  assert.equal(savedDocument.extraction, null);
  const result = await workflow.retryExtraction(savedDocument.document_id);
  assert.equal(attempts, 2);
  assert.equal(result.extraction_status, "pending");
  assert.equal(result.extraction, null);
});

test("retry rejects mismatched IDs and malformed pending/extracted responses", async () => {
  for (const response of [
    { ...pendingDocumentResponse, document_id: "another-doc" },
    { ...pendingDocumentResponse, extraction: extraction },
    { ...pendingLabRetryResponse, extraction: null },
    { ...pendingLabRetryResponse, extraction: { ...extraction, extracted_fields: null } },
  ]) {
    const workflow = createDocumentWorkflow({ post: async () => ({ data: response }) });
    await assert.rejects(workflow.retryExtraction("retry-doc"), /invalid retry response/);
  }
});

test("simultaneous extraction retries for one document are prevented", async () => {
  let resolvePost;
  let calls = 0;
  const workflow = createDocumentWorkflow({
    post: async () => {
      calls += 1;
      return await new Promise((resolve) => { resolvePost = resolve; });
    },
  });
  const first = workflow.retryExtraction("retry-doc");
  await assert.rejects(workflow.retryExtraction("retry-doc"), /already running/);
  assert.equal(calls, 1);
  resolvePost({ data: pendingLabRetryResponse });
  await first;
});

test("confirmation calls authenticated endpoint contract and accepts confirmed response", async () => {
  let request;
  const workflow = createDocumentWorkflow({
    async post(url, data) {
      request = { url, data };
      return {
        data: {
          success: true,
          document_id: "doc-123",
          status: "confirmed",
          records_inserted: 1,
        },
      };
    },
  });
  const records = [
    {
      test_name: "Hemoglobin",
      value: 13.4,
      unit: "g/dL",
      reference_min: null,
      reference_max: null,
      status: null,
    },
  ];
  const result = await workflow.confirm("doc-123", records);
  assert.deepEqual(request, {
    url: "/documents/doc-123/confirm",
    data: { records },
  });
  assert.equal(result.status, "confirmed");
});

test("unauthorized and failed confirmation responses do not produce success", async () => {
  const workflow = createDocumentWorkflow({
    post: async () => {
      throw { status: 401, message: "unauthorized" };
    },
  });
  await assert.rejects(
    workflow.confirm("doc-123", [
      {
        test_name: "A",
        value: 1,
        unit: null,
        reference_min: null,
        reference_max: null,
        status: null,
      },
    ]),
    (error) => error.status === 401,
  );

  const rejected = createDocumentWorkflow({
    post: async () => ({
      data: {
        success: false,
        document_id: "doc-123",
        status: "pending",
        records_inserted: 0,
      },
    }),
  });
  await assert.rejects(
    rejected.confirm("doc-123", [
      {
        test_name: "A",
        value: 1,
        unit: null,
        reference_min: null,
        reference_max: null,
        status: null,
      },
    ]),
    /did not confirm/,
  );
});

test("prescription confirmation sends only the document identifier and accepts repeat confirmation", async () => {
  let request;
  const workflow = createDocumentWorkflow({
    async post(url, data) {
      request = { url, data };
      return {
        data: {
          success: true,
          document_id: "rx-doc",
          status: "already_confirmed",
          items_inserted: 0,
        },
      };
    },
  });
  const result = await workflow.confirmPrescription("rx-doc");
  assert.deepEqual(request, {
    url: "/documents/rx-doc/prescription/confirm",
    data: undefined,
  });
  assert.equal(result.status, "already_confirmed");
});

test("simultaneous prescription confirmation requests for one document are deduplicated", async () => {
  let calls = 0;
  let releaseRequest;
  const workflow = createDocumentWorkflow({
    post: async () => {
      calls += 1;
      await new Promise((resolve) => { releaseRequest = resolve; });
      return { data: {
        success: true,
        document_id: "rx-doc",
        status: "confirmed",
        items_inserted: 1,
      } };
    },
  });
  const first = workflow.confirmPrescription("rx-doc");
  await assert.rejects(
    workflow.confirmPrescription("rx-doc"),
    /already running/,
  );
  releaseRequest();
  assert.equal((await first).status, "confirmed");
  assert.equal(calls, 1);
});

test("prescription rejection persists document-level status without medication payload", async () => {
  let request;
  const workflow = createDocumentWorkflow({
    async post(url, data) {
      request = { url, data };
      return {
        data: { success: true, document_id: "rx-doc", status: "rejected" },
      };
    },
  });
  const result = await workflow.rejectPrescription("rx-doc");
  assert.deepEqual(request, {
    url: "/documents/rx-doc/prescription/reject",
    data: undefined,
  });
  assert.equal(result.status, "rejected");
});

test("invalid prescription action status is not reported as successful", async () => {
  const workflow = createDocumentWorkflow({
    post: async () => ({
      data: {
        success: true,
        document_id: "rx-doc",
        status: "pending_confirmation",
        items_inserted: 0,
      },
    }),
  });
  await assert.rejects(
    workflow.confirmPrescription("rx-doc"),
    /did not confirm the prescription/,
  );
});

test("report date correction sends an explicit ISO date for the saved document", async () => {
  let request;
  const workflow = createDocumentWorkflow({
    async post(url, data) {
      request = { url, data };
      return { data: {
        success: true,
        document_id: "lab-doc",
        report_date: "2026-11-15",
      } };
    },
  });
  const result = await workflow.saveReportDate("lab-doc", "2026-11-15");
  assert.equal(result.report_date, "2026-11-15");
  assert.deepEqual(request, {
    url: "/documents/lab-doc/report-date",
    data: { report_date: "2026-11-15" },
  });
  await assert.rejects(workflow.saveReportDate("lab-doc", "2026-02-30"), /valid report date/);
});

test("dashboard refresh invalidates the health intelligence query family", async () => {
  let invalidated;
  await refreshHealthIntelligence({
    invalidateQueries: async (options) => {
      invalidated = options.queryKey;
    },
  });
  assert.deepEqual(invalidated, ["health-intelligence"]);
});

test("prescription comparison explains the empty confirmed-history state", () => {
  assert.match(
    prescriptionComparisonEmptyMessage([]),
    /Two confirmed prescriptions/,
  );
  assert.match(
    prescriptionComparisonEmptyMessage([{ id: "rx1" }]),
    /Two confirmed prescriptions/,
  );
  assert.equal(
    prescriptionComparisonEmptyMessage([{ id: "rx1" }, { id: "rx2" }]),
    null,
  );
});
