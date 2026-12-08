import type {
  CopilotMessage,
  HealthActivityItem,
  HealthRecord,
} from '../types/health.types';
import {
  buildReportComparison,
  formatRecordDate,
} from '../components/recordDisplayUtils';

/**
 * Clearly labelled DEMO DATA for Stages 7–8 frontend development.
 * None of these values represent real patient records.
 * Only records with `verificationStatus === 'verified'` are treated as confirmed.
 */
export const DEMO_HEALTH_RECORDS: HealthRecord[] = [
  {
    id: 'demo-rec-001',
    recordDate: '2026-04-12',
    recordType: 'lab_report',
    title: 'Comprehensive Metabolic & Blood Panel (Demo)',
    sourceDocumentName: 'DEMO_Annual_Lab_Panel_Apr2026.pdf',
    providerOrLab: 'Demo Diagnostic Laboratory',
    verificationStatus: 'verified',
    verifiedAt: '2026-04-13T09:15:00Z',
    summary:
      'Demo baseline blood panel with fasting glucose, HbA1c, hemoglobin, and lipid measurements.',
    isDemoData: true,
    measurements: [
      {
        id: 'demo-m-001',
        metricKey: 'fasting_glucose',
        label: 'Fasting Glucose',
        value: 98,
        unit: 'mg/dL',
        referenceRange: '70–99 mg/dL',
      },
      {
        id: 'demo-m-002',
        metricKey: 'hba1c',
        label: 'HbA1c',
        value: 5.5,
        unit: '%',
        referenceRange: '< 5.7 %',
      },
      {
        id: 'demo-m-003',
        metricKey: 'hemoglobin',
        label: 'Hemoglobin',
        value: 13.6,
        unit: 'g/dL',
        referenceRange: '12.0–15.5 g/dL',
      },
      {
        id: 'demo-m-004',
        metricKey: 'ldl_cholesterol',
        label: 'LDL Cholesterol',
        value: 112,
        unit: 'mg/dL',
        referenceRange: '< 100 mg/dL',
      },
    ],
    notes: 'Sample record created for frontend timeline and chart verification.',
  },
  {
    id: 'demo-rec-002',
    recordDate: '2026-06-18',
    recordType: 'vital_check',
    title: 'Routine Outpatient Vitals Check (Demo)',
    sourceDocumentName: 'DEMO_Clinic_Vitals_Jun2026.pdf',
    providerOrLab: 'Demo Primary Care Clinic',
    verificationStatus: 'verified',
    verifiedAt: '2026-06-18T16:40:00Z',
    summary:
      'Demo outpatient visit recording resting blood pressure and resting heart rate.',
    isDemoData: true,
    measurements: [
      {
        id: 'demo-m-005',
        metricKey: 'systolic_bp',
        label: 'Systolic Blood Pressure',
        value: 122,
        unit: 'mmHg',
      },
      {
        id: 'demo-m-006',
        metricKey: 'diastolic_bp',
        label: 'Diastolic Blood Pressure',
        value: 78,
        unit: 'mmHg',
      },
      {
        id: 'demo-m-007',
        metricKey: 'resting_hr',
        label: 'Resting Heart Rate',
        value: 72,
        unit: 'bpm',
      },
    ],
  },
  {
    id: 'demo-rec-003',
    recordDate: '2026-08-05',
    recordType: 'lab_report',
    title: 'Mid-Year Follow-Up Blood Panel (Demo)',
    sourceDocumentName: 'DEMO_FollowUp_BloodTest_Aug2026.pdf',
    providerOrLab: 'Demo Diagnostic Laboratory',
    verificationStatus: 'verified',
    verifiedAt: '2026-08-06T11:20:00Z',
    summary:
      'Demo mid-year follow-up panel including glucose, HbA1c, hemoglobin, LDL cholesterol, and Vitamin D.',
    isDemoData: true,
    measurements: [
      {
        id: 'demo-m-008',
        metricKey: 'fasting_glucose',
        label: 'Fasting Glucose',
        value: 94,
        unit: 'mg/dL',
        referenceRange: '70–99 mg/dL',
      },
      {
        id: 'demo-m-009',
        metricKey: 'hba1c',
        label: 'HbA1c',
        value: 5.4,
        unit: '%',
        referenceRange: '< 5.7 %',
      },
      {
        id: 'demo-m-010',
        metricKey: 'hemoglobin',
        label: 'Hemoglobin',
        value: 13.8,
        unit: 'g/dL',
        referenceRange: '12.0–15.5 g/dL',
      },
      {
        id: 'demo-m-011',
        metricKey: 'ldl_cholesterol',
        label: 'LDL Cholesterol',
        value: 104,
        unit: 'mg/dL',
        referenceRange: '< 100 mg/dL',
      },
      {
        id: 'demo-m-012',
        metricKey: 'vitamin_d',
        label: 'Vitamin D (25-OH)',
        value: 29,
        unit: 'ng/mL',
        referenceRange: '30–100 ng/mL',
      },
    ],
    notes: 'Previous lab report used for side-by-side comparison demo.',
  },
  {
    id: 'demo-rec-004',
    recordDate: '2026-09-22',
    recordType: 'clinical_note',
    title: 'Annual Wellness Visit Summary (Demo)',
    sourceDocumentName: 'DEMO_Wellness_Visit_Summary_Sep2026.pdf',
    providerOrLab: 'Demo Primary Care Clinic',
    verificationStatus: 'verified',
    verifiedAt: '2026-09-23T08:50:00Z',
    summary:
      'Demo visit summary documenting blood pressure check and scheduled November repeat labs.',
    isDemoData: true,
    measurements: [
      {
        id: 'demo-m-013',
        metricKey: 'systolic_bp',
        label: 'Systolic Blood Pressure',
        value: 118,
        unit: 'mmHg',
      },
      {
        id: 'demo-m-014',
        metricKey: 'diastolic_bp',
        label: 'Diastolic Blood Pressure',
        value: 76,
        unit: 'mmHg',
      },
      {
        id: 'demo-m-015',
        metricKey: 'resting_hr',
        label: 'Resting Heart Rate',
        value: 70,
        unit: 'bpm',
      },
    ],
  },
  {
    id: 'demo-rec-005',
    recordDate: '2026-11-14',
    recordType: 'lab_report',
    title: 'Autumn Blood & Metabolic Panel (Demo)',
    sourceDocumentName: 'DEMO_Autumn_Blood_Panel_Nov2026.pdf',
    providerOrLab: 'Demo Diagnostic Laboratory',
    verificationStatus: 'verified',
    verifiedAt: '2026-11-15T10:05:00Z',
    summary:
      'Latest demo confirmed lab report including glucose, HbA1c, hemoglobin, LDL cholesterol, and TSH (Vitamin D not measured in this panel).',
    isDemoData: true,
    measurements: [
      {
        id: 'demo-m-016',
        metricKey: 'fasting_glucose',
        label: 'Fasting Glucose',
        value: 91,
        unit: 'mg/dL',
        referenceRange: '70–99 mg/dL',
      },
      {
        id: 'demo-m-017',
        metricKey: 'hba1c',
        label: 'HbA1c',
        value: 5.4,
        unit: '%',
        referenceRange: '< 5.7 %',
      },
      {
        id: 'demo-m-018',
        metricKey: 'hemoglobin',
        label: 'Hemoglobin',
        value: 14.1,
        unit: 'g/dL',
        referenceRange: '12.0–15.5 g/dL',
      },
      {
        id: 'demo-m-019',
        metricKey: 'ldl_cholesterol',
        label: 'LDL Cholesterol',
        value: 98,
        unit: 'mg/dL',
        referenceRange: '< 100 mg/dL',
      },
      {
        id: 'demo-m-020',
        metricKey: 'tsh',
        label: 'Thyroid Stimulating Hormone (TSH)',
        value: 2.1,
        unit: 'mIU/L',
        referenceRange: '0.4–4.0 mIU/L',
      },
    ],
    notes: 'Latest confirmed lab report for comparison against August 2026 panel.',
  },
  {
    id: 'demo-rec-006',
    recordDate: '2026-11-28',
    recordType: 'vital_check',
    title: 'Late-November Home Vitals Log (Demo)',
    sourceDocumentName: 'DEMO_Home_BP_Log_Nov2026.pdf',
    providerOrLab: 'Demo Connected Cuff Export',
    verificationStatus: 'verified',
    verifiedAt: '2026-11-28T19:10:00Z',
    summary:
      'Demo verified vitals entry recording resting blood pressure and heart rate.',
    isDemoData: true,
    measurements: [
      {
        id: 'demo-m-021',
        metricKey: 'systolic_bp',
        label: 'Systolic Blood Pressure',
        value: 119,
        unit: 'mmHg',
      },
      {
        id: 'demo-m-022',
        metricKey: 'diastolic_bp',
        label: 'Diastolic Blood Pressure',
        value: 76,
        unit: 'mmHg',
      },
      {
        id: 'demo-m-023',
        metricKey: 'resting_hr',
        label: 'Resting Heart Rate',
        value: 69,
        unit: 'bpm',
      },
    ],
  },
  {
    id: 'demo-rec-007',
    recordDate: '2026-12-03',
    recordType: 'imaging_summary',
    title: 'Chest X-Ray Summary (Pending Verification Demo)',
    sourceDocumentName: 'DEMO_Chest_Imaging_Dec2026.pdf',
    providerOrLab: 'Demo Radiology Center',
    verificationStatus: 'pending_verification',
    summary:
      'Sample unconfirmed document awaiting the upstream verification module. Excluded from verified metrics and charts.',
    isDemoData: true,
    measurements: [],
  },
];

export const DEMO_RECENT_ACTIVITY: HealthActivityItem[] = [
  {
    id: 'demo-act-001',
    timestamp: '2026-12-03T14:22:00Z',
    action: 'Document queued for verification review',
    recordId: 'demo-rec-007',
    sourceDocumentName: 'DEMO_Chest_Imaging_Dec2026.pdf',
    verificationStatus: 'pending_verification',
    isDemoData: true,
  },
  {
    id: 'demo-act-002',
    timestamp: '2026-11-28T19:10:00Z',
    action: 'Vitals log confirmed by verification module',
    recordId: 'demo-rec-006',
    sourceDocumentName: 'DEMO_Home_BP_Log_Nov2026.pdf',
    verificationStatus: 'verified',
    isDemoData: true,
  },
  {
    id: 'demo-act-003',
    timestamp: '2026-11-15T10:05:00Z',
    action: 'Blood panel confirmed by verification module',
    recordId: 'demo-rec-005',
    sourceDocumentName: 'DEMO_Autumn_Blood_Panel_Nov2026.pdf',
    verificationStatus: 'verified',
    isDemoData: true,
  },
  {
    id: 'demo-act-004',
    timestamp: '2026-09-23T08:50:00Z',
    action: 'Wellness visit summary confirmed by verification module',
    recordId: 'demo-rec-004',
    sourceDocumentName: 'DEMO_Wellness_Visit_Summary_Sep2026.pdf',
    verificationStatus: 'verified',
    isDemoData: true,
  },
];

export const SUGGESTED_COPILOT_QUESTIONS: string[] = [
  'Show my latest blood test results.',
  'Compare my previous and latest reports.',
  'What changes are visible in my recorded health history?',
];

export const INITIAL_DEMO_COPILOT_MESSAGES: CopilotMessage[] = [
  {
    id: 'demo-msg-welcome',
    role: 'assistant',
    createdAt: '2026-12-08T09:00:00Z',
    grounded: true,
    isDemoResponse: true,
    content:
      'Welcome to your Personal Health Copilot (Mock UI Preview). Ask questions about your confirmed demo records below. Responses cite only available demo documents and do not provide medical diagnoses or treatment advice.',
    sources: [],
  },
];

/**
 * Generates deterministic, strictly record-grounded mock answers from DEMO_HEALTH_RECORDS.
 * Never fabricates medical interpretations or pretends Gemini is connected.
 */
export function buildMockCopilotReply(question: string): CopilotMessage {
  const normalized = question.trim().toLowerCase();
  const confirmed = DEMO_HEALTH_RECORDS.filter(
    (r) => r.verificationStatus === 'verified'
  ).sort((a, b) => b.recordDate.localeCompare(a.recordDate));

  const labReports = confirmed.filter((r) => r.recordType === 'lab_report');
  const latestLab = labReports[0] ?? null;
  const previousLab = labReports[1] ?? null;
  const createdAt = new Date().toISOString();

  // Guard against diagnostic or treatment recommendation questions
  const clinicalAdviceKeywords = [
    'diagnos',
    'prescrib',
    'medication',
    'medicine',
    'dosage',
    'dose',
    'should i take',
    'treat',
    'cure',
    'do i have',
    'am i sick',
    'what disease',
  ];
  if (clinicalAdviceKeywords.some((kw) => normalized.includes(kw))) {
    return {
      id: `demo-msg-${Date.now()}`,
      role: 'assistant',
      createdAt,
      grounded: false,
      isDemoResponse: true,
      unsupportedNotice:
        'Unsupported request: Chikitsa Personal Copilot only summarizes recorded values and cannot provide diagnoses, prescriptions, or treatment recommendations.',
      content:
        'I cannot provide a medical diagnosis, prescribe medication, or recommend treatment changes. Please consult a qualified clinician for medical interpretation. If helpful, I can summarize the measurements already recorded in your confirmed demo documents.',
      sources: [],
    };
  }

  // Latest blood test results
  if (
    normalized.includes('latest blood') ||
    normalized.includes('blood test') ||
    normalized.includes('latest lab') ||
    normalized.includes('latest result')
  ) {
    if (!latestLab) {
      return {
        id: `demo-msg-${Date.now()}`,
        role: 'assistant',
        createdAt,
        grounded: false,
        isDemoResponse: true,
        unsupportedNotice:
          'No confirmed blood test reports are available in the current record set.',
        content:
          'I could not find any confirmed blood test reports in your available records.',
        sources: [],
      };
    }

    const lines = latestLab.measurements
      .map((m) => `- ${m.label}: ${m.value} ${m.unit}`)
      .join('\n');

    return {
      id: `demo-msg-${Date.now()}`,
      role: 'assistant',
      createdAt,
      grounded: true,
      isDemoResponse: true,
      content: `Mock Copilot Preview (Demo Data — Gemini backend not yet connected):\n\nYour latest confirmed blood panel is "${latestLab.title}" dated ${formatRecordDate(latestLab.recordDate)}:\n${lines}`,
      sources: [
        {
          recordId: latestLab.id,
          sourceDocumentName: latestLab.sourceDocumentName,
          recordDate: latestLab.recordDate,
          recordType: latestLab.recordType,
          excerpt: latestLab.summary,
        },
      ],
    };
  }

  // Compare previous and latest reports
  if (
    normalized.includes('compare') ||
    normalized.includes('previous and latest')
  ) {
    if (!previousLab || !latestLab) {
      return {
        id: `demo-msg-${Date.now()}`,
        role: 'assistant',
        createdAt,
        grounded: false,
        isDemoResponse: true,
        unsupportedNotice:
          'At least two confirmed comparable reports are required to perform a comparison.',
        content:
          'There are not enough confirmed reports in your history to compare previous and latest measurements.',
        sources: [],
      };
    }

    const comparison = buildReportComparison(previousLab, latestLab, true);
    const comparableLines = comparison.rows
      .map((row) => {
        if (!row.comparable) {
          return `- ${row.label}: ${row.incompatibilityReason ?? 'Not directly comparable'}`;
        }
        const directionText =
          row.changeDirection === 'increased'
            ? `increased (+${row.delta} ${row.unit})`
            : row.changeDirection === 'decreased'
              ? `decreased (${row.delta} ${row.unit})`
              : 'unchanged';
        return `- ${row.label}: ${row.previousValue} ${row.previousUnit} → ${row.latestValue} ${row.latestUnit} (${directionText})`;
      })
      .join('\n');

    return {
      id: `demo-msg-${Date.now()}`,
      role: 'assistant',
      createdAt,
      grounded: true,
      isDemoResponse: true,
      content: `Mock Copilot Preview (Demo Data — Gemini backend not yet connected):\n\nComparing ${formatRecordDate(previousLab.recordDate)} against ${formatRecordDate(latestLab.recordDate)} (factual changes only, no clinical judgement):\n${comparableLines}`,
      sources: [
        {
          recordId: latestLab.id,
          sourceDocumentName: latestLab.sourceDocumentName,
          recordDate: latestLab.recordDate,
          recordType: latestLab.recordType,
          excerpt: latestLab.summary,
        },
        {
          recordId: previousLab.id,
          sourceDocumentName: previousLab.sourceDocumentName,
          recordDate: previousLab.recordDate,
          recordType: previousLab.recordType,
          excerpt: previousLab.summary,
        },
      ],
    };
  }

  // Changes visible in recorded health history
  if (
    normalized.includes('change') ||
    normalized.includes('history') ||
    normalized.includes('trend')
  ) {
    const earliestLab = labReports[labReports.length - 1];
    const bpRecords = confirmed
      .filter((r) =>
        r.measurements.some((m) => m.metricKey === 'systolic_bp')
      )
      .sort((a, b) => a.recordDate.localeCompare(b.recordDate));

    const earliestBp = bpRecords[0];
    const latestBp = bpRecords[bpRecords.length - 1];

    const summaryLines: string[] = [];
    if (earliestLab && latestLab && earliestLab.id !== latestLab.id) {
      const comp = buildReportComparison(earliestLab, latestLab, true);
      for (const row of comp.rows) {
        if (row.comparable) {
          summaryLines.push(
            `- ${row.label}: ${row.previousValue} ${row.previousUnit} (${formatRecordDate(earliestLab.recordDate)}) → ${row.latestValue} ${row.latestUnit} (${formatRecordDate(latestLab.recordDate)}) [${row.changeDirection}]`
          );
        }
      }
    }

    if (earliestBp && latestBp && earliestBp.id !== latestBp.id) {
      const prevSys = earliestBp.measurements.find(
        (m) => m.metricKey === 'systolic_bp'
      );
      const latSys = latestBp.measurements.find(
        (m) => m.metricKey === 'systolic_bp'
      );
      if (prevSys && latSys) {
        summaryLines.push(
          `- Systolic Blood Pressure: ${prevSys.value} ${prevSys.unit} (${formatRecordDate(earliestBp.recordDate)}) → ${latSys.value} ${latSys.unit} (${formatRecordDate(latestBp.recordDate)})`
        );
      }
    }

    const cited = [latestLab, earliestLab, latestBp, earliestBp].filter(
      (item, index, arr): item is HealthRecord =>
        Boolean(item) && arr.findIndex((x) => x?.id === item?.id) === index
    );

    return {
      id: `demo-msg-${Date.now()}`,
      role: 'assistant',
      createdAt,
      grounded: true,
      isDemoResponse: true,
      content: `Mock Copilot Preview (Demo Data — Gemini backend not yet connected):\n\nRecorded longitudinal changes across your confirmed demo records:\n${summaryLines.join('\n')}`,
      sources: cited.map((rec) => ({
        recordId: rec.id,
        sourceDocumentName: rec.sourceDocumentName,
        recordDate: rec.recordDate,
        recordType: rec.recordType,
        excerpt: rec.summary,
      })),
    };
  }

  // Specific metric lookup (e.g., glucose, hemoglobin, hba1c, cholesterol, blood pressure, tsh, vitamin d)
  const metricMatches = confirmed
    .flatMap((record) =>
      record.measurements
        .filter(
          (m) =>
            normalized.includes(m.label.toLowerCase()) ||
            normalized.includes(m.metricKey.replace('_', ' '))
        )
        .map((measurement) => ({ record, measurement }))
    )
    .sort((a, b) => b.record.recordDate.localeCompare(a.record.recordDate));

  if (metricMatches.length > 0) {
    const lines = metricMatches.map(
      ({ record, measurement }) =>
        `- ${formatRecordDate(record.recordDate)}: ${measurement.label} = ${measurement.value} ${measurement.unit} (${record.sourceDocumentName})`
    );
    const uniqueRecords = Array.from(
      new Map(metricMatches.map((m) => [m.record.id, m.record])).values()
    );

    return {
      id: `demo-msg-${Date.now()}`,
      role: 'assistant',
      createdAt,
      grounded: true,
      isDemoResponse: true,
      content: `Mock Copilot Preview (Demo Data — Gemini backend not yet connected):\n\nRecorded values matching your query:\n${lines.join('\n')}`,
      sources: uniqueRecords.map((rec) => ({
        recordId: rec.id,
        sourceDocumentName: rec.sourceDocumentName,
        recordDate: rec.recordDate,
        recordType: rec.recordType,
        excerpt: rec.summary,
      })),
    };
  }

  // Unsupported / not present in confirmed records
  return {
    id: `demo-msg-${Date.now()}`,
    role: 'assistant',
    createdAt,
    grounded: false,
    isDemoResponse: true,
    unsupportedNotice:
      'This question could not be answered from your available confirmed records.',
    content:
      'The available confirmed demo records do not contain information to answer that question. Try asking about your latest blood test results, comparing your previous and latest reports, or changes in your recorded health history.',
    sources: [],
  };
}
