import test from "node:test";
import assert from "node:assert/strict";
import {
  buildMultiSummaryHighlights,
  formatCellReferenceInterval,
  formatComparisonCell,
  formatComparisonDifference,
  formatMonthLabel,
  formatMultiSignedDelta,
  formatRowReferenceRange,
  getReferenceStatusDisplay,
  getTrendDisplay,
  getValueChangeDisplay,
  isComparableLabReport,
  orderReportsChronologically,
  validateMonthRange,
  validateMultiReportSelection,
  validateReportPairForComparison,
} from "../src/modules/health-intelligence/services/reportComparison.ts";

test("orderReportsChronologically always places older report as Report 1 and newer as Report 2", () => {
  const marchReport = {
    id: "doc-mar",
    documentName: "march-cbc.pdf",
    documentType: "lab_report",
    reportDate: "2025-03-10",
    results: [],
  };
  const novemberReport = {
    id: "doc-nov",
    documentName: "november-cbc.jpg",
    documentType: "lab_report",
    reportDate: "2025-11-22",
    results: [],
  };

  const alreadyOrdered = orderReportsChronologically(marchReport, novemberReport);
  assert.equal(alreadyOrdered.older.id, "doc-mar");
  assert.equal(alreadyOrdered.newer.id, "doc-nov");
  assert.equal(alreadyOrdered.swapped, false);

  const reversed = orderReportsChronologically(novemberReport, marchReport);
  assert.equal(reversed.older.id, "doc-mar");
  assert.equal(reversed.newer.id, "doc-nov");
  assert.equal(reversed.swapped, true);
});

test("isComparableLabReport filters out undated reports and prescriptions", () => {
  assert.equal(
    isComparableLabReport({
      id: "1",
      documentName: "lab.pdf",
      documentType: "lab_report",
      reportDate: "2025-04-01",
      results: [],
    }),
    true,
  );
  assert.equal(
    isComparableLabReport({
      id: "2",
      documentName: "undated.pdf",
      documentType: "lab_report",
      reportDate: null,
      results: [],
    }),
    false,
  );
  assert.equal(
    isComparableLabReport({
      id: "3",
      documentName: "rx.pdf",
      documentType: "prescription",
      reportDate: "2025-04-01",
      results: [],
    }),
    false,
  );
});

const baseRow = {
  previous_report_date: "2025-03-10",
  latest_report_date: "2025-11-22",
  previous_document_id: "doc-mar",
  latest_document_id: "doc-nov",
  warnings: [],
  explanation: null,
};

test("comparison table formatters handle increased, decreased, and unchanged values", () => {
  const increasedRow = {
    ...baseRow,
    test_name: "Hemoglobin",
    kind: "matched",
    previous: [{ value: 10, unit: "g/dL", reference_min: 12, reference_max: 16, status: null }],
    latest: [{ value: 15, unit: "g/dL", reference_min: 12, reference_max: 16, status: null }],
    present_in_both: true,
    difference: 5,
    percentage_change: 50,
  };
  assert.deepEqual(formatComparisonDifference(increasedRow), {
    primary: "+5 g/dL",
    percentage: "+50.0%",
    note: null,
  });
  assert.deepEqual(getValueChangeDisplay(increasedRow), {
    label: "Increased",
    tone: "increased",
  });
  assert.equal(formatRowReferenceRange(increasedRow), "Ref: 12 – 16 g/dL");

  const decreasedRow = {
    ...baseRow,
    test_name: "Cholesterol",
    kind: "matched",
    previous: [{ value: 15, unit: "mg/dL", reference_min: null, reference_max: 200, status: null }],
    latest: [{ value: 10, unit: "mg/dL", reference_min: null, reference_max: 200, status: null }],
    present_in_both: true,
    difference: -5,
    percentage_change: -33.3333,
  };
  assert.deepEqual(formatComparisonDifference(decreasedRow), {
    primary: "-5 mg/dL",
    percentage: "-33.3%",
    note: null,
  });
  assert.deepEqual(getValueChangeDisplay(decreasedRow), {
    label: "Decreased",
    tone: "decreased",
  });

  const unchangedRow = {
    ...baseRow,
    test_name: "Calcium",
    kind: "matched",
    previous: [{ value: 10, unit: "mg/dL", reference_min: 8.5, reference_max: 10.5, status: null }],
    latest: [{ value: 10, unit: "mg/dL", reference_min: 8.5, reference_max: 10.5, status: null }],
    present_in_both: true,
    difference: 0,
    percentage_change: 0,
  };
  assert.deepEqual(formatComparisonDifference(unchangedRow), {
    primary: "0 mg/dL",
    percentage: null,
    note: null,
  });
  assert.deepEqual(getValueChangeDisplay(unchangedRow), {
    label: "Unchanged",
    tone: "unchanged",
  });
});

test("comparison table formatters handle missing components, unit mismatches, and duplicates", () => {
  const missingLatestCell = formatComparisonCell([], true);
  assert.equal(missingLatestCell.primary, "Not recorded");
  assert.equal(missingLatestCell.isMissing, true);

  const duplicateCell = formatComparisonCell(
    [
      { value: 5, unit: "mmol/L", reference_min: null, reference_max: null, status: null },
      { value: 6, unit: "mmol/L", reference_min: null, reference_max: null, status: null },
    ],
    false,
  );
  assert.equal(duplicateCell.primary, "5 mmol/L, 6 mmol/L");
  assert.equal(duplicateCell.isDuplicate, true);

  const unitMismatchRow = {
    ...baseRow,
    test_name: "Sodium",
    kind: "unit_mismatch",
    previous: [{ value: 140, unit: "mmol/L", reference_min: null, reference_max: null, status: null }],
    latest: [{ value: 142, unit: "mg/L", reference_min: null, reference_max: null, status: null }],
    present_in_both: true,
    difference: null,
    percentage_change: null,
  };
  assert.deepEqual(formatComparisonDifference(unitMismatchRow), {
    primary: "Not calculated",
    percentage: null,
    note: "Units differ (mmol/L vs mg/L)",
  });
  assert.deepEqual(getValueChangeDisplay(unitMismatchRow), {
    label: "Unit mismatch",
    tone: "warning",
  });

  const ambiguousRow = {
    ...baseRow,
    test_name: "Potassium",
    kind: "ambiguous",
    previous: [{ value: 4, unit: "mmol/L", reference_min: null, reference_max: null, status: null }],
    latest: [
      { value: 5, unit: "mmol/L", reference_min: null, reference_max: null, status: null },
      { value: 6, unit: "mmol/L", reference_min: null, reference_max: null, status: null },
    ],
    present_in_both: true,
    difference: null,
    percentage_change: null,
  };
  assert.deepEqual(getValueChangeDisplay(ambiguousRow), {
    label: "Needs review",
    tone: "warning",
  });
});

test("month-range validation and label formatting enforce chronological bounds", () => {
  assert.equal(formatMonthLabel("2026-12"), "December 2026");
  assert.equal(formatMonthLabel("2027-03"), "March 2027");
  assert.equal(validateMonthRange("2026-12", "2027-03"), null);
  assert.equal(validateMonthRange("2026-12", "2026-12"), null);
  assert.equal(validateMonthRange("", "2027-03"), null);
  assert.match(
    validateMonthRange("2027-04", "2027-03") ?? "",
    /From Month cannot be later than To Month/,
  );
  assert.match(
    validateMonthRange("2026-13", "2027-03") ?? "",
    /YYYY-MM/,
  );
});

test("report pair validation rejects cross-profile, missing-date, same-doc, and prescription pairs", () => {
  const docA = {
    id: "doc-1",
    profile_id: "profile-1",
    document_type: "lab_report",
    report_date: "2026-12-02",
  };
  const docB = {
    id: "doc-2",
    profile_id: "profile-1",
    document_type: "lab_report",
    report_date: "2027-03-10",
  };
  const docOtherProfile = {
    id: "doc-3",
    profile_id: "profile-2",
    document_type: "lab_report",
    report_date: "2027-03-10",
  };
  const docRx = {
    id: "doc-4",
    profile_id: "profile-1",
    document_type: "prescription",
    report_date: "2027-03-10",
  };

  assert.equal(validateReportPairForComparison(docA, docB), null);
  assert.match(
    validateReportPairForComparison(docA, docA) ?? "",
    /two distinct reports/i,
  );
  assert.match(
    validateReportPairForComparison(docA, docOtherProfile) ?? "",
    /different health profiles/i,
  );
  assert.match(
    validateReportPairForComparison(docA, docRx) ?? "",
    /Only laboratory reports/i,
  );
  assert.match(
    validateReportPairForComparison(docA, { ...docB, report_date: null }) ?? "",
    /report date/i,
  );

  const ordered = orderReportsChronologically(docB, docA);
  assert.equal(ordered.older.id, "doc-1");
  assert.equal(ordered.newer.id, "doc-2");
  assert.equal(ordered.swapped, true);
});

test("multi-report validation rejects cross-profile, single-report, undated, and prescription selections", () => {
  const reports = [
    { id: "r1", profile_id: "p1", document_type: "lab_report", report_date: "2026-06-01" },
    { id: "r2", profile_id: "p1", document_type: "lab_report", report_date: "2026-07-01" },
    { id: "r3", profile_id: "p1", document_type: "lab_report", report_date: "2026-08-01" },
    { id: "r4", profile_id: "p1", document_type: "lab_report", report_date: "2026-09-01" },
    { id: "r5", profile_id: "p1", document_type: "lab_report", report_date: "2026-10-01" },
  ];
  assert.equal(validateMultiReportSelection(reports), null);
  assert.match(validateMultiReportSelection([reports[0]]) ?? "", /at least two/i);
  assert.match(
    validateMultiReportSelection([reports[0], { ...reports[1], profile_id: "p2" }]) ?? "",
    /different family health profiles/i,
  );
  assert.match(
    validateMultiReportSelection([reports[0], { ...reports[1], document_type: "prescription" }]) ?? "",
    /Only laboratory reports/i,
  );
  assert.match(
    validateMultiReportSelection([reports[0], { ...reports[1], report_date: null }]) ?? "",
    /printed report dates/i,
  );
});

test("multi-report delta, trend, reference interval, and summary formatters behave accurately", () => {
  assert.deepEqual(formatMultiSignedDelta(1.8, "g/dL", 16.07), {
    primary: "+1.8 g/dL",
    percentage: "+16.1%",
  });
  assert.deepEqual(formatMultiSignedDelta(92, "mg/dL", null), {
    primary: "+92 mg/dL",
    percentage: null,
  });
  assert.deepEqual(formatMultiSignedDelta(null, "mmol/L", null), {
    primary: "Not calculated",
    percentage: null,
  });

  assert.equal(getTrendDisplay("fluctuating").label, "Fluctuating");
  assert.equal(getTrendDisplay("increasing").label, "Increasing");
  assert.equal(getTrendDisplay("decreasing").label, "Decreased");
  assert.equal(getTrendDisplay("stable").label, "Stable");
  assert.equal(getTrendDisplay("insufficient_data").label, "Insufficient data");

  assert.equal(getReferenceStatusDisplay("below").label, "Below range");
  assert.equal(getReferenceStatusDisplay("within").label, "Within range");
  assert.equal(getReferenceStatusDisplay("above").label, "Above range");
  assert.equal(getReferenceStatusDisplay("unavailable").label, "Range unavailable");

  assert.equal(
    formatCellReferenceInterval({
      reference_min: 12.0,
      reference_max: 16.0,
      reference_unit: "g/dL",
    }),
    "12 – 16 g/dL",
  );
  assert.equal(
    formatCellReferenceInterval({
      reference_min: null,
      reference_max: null,
      reference_unit: null,
    }),
    "Reference range unavailable",
  );

  const highlights = buildMultiSummaryHighlights([
    { trend: "fluctuating", unit_compatible: true, summary_text: "Haemoglobin increased overall." },
    { trend: "insufficient_data", unit_compatible: true, summary_text: "Skipped row." },
    { trend: "insufficient_data", unit_compatible: false, summary_text: "Sodium units differ." },
  ]);
  assert.deepEqual(highlights, [
    "Haemoglobin increased overall.",
    "Sodium units differ.",
  ]);
});
