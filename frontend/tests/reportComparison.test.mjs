import test from "node:test";
import assert from "node:assert/strict";
import {
  formatComparisonCell,
  formatComparisonDifference,
  formatRowReferenceRange,
  getValueChangeDisplay,
  isComparableLabReport,
  orderReportsChronologically,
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
