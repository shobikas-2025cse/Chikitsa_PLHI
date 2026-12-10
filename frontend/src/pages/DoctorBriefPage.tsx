import React, { useCallback, useEffect, useState } from 'react';
import { ApiError } from '../services/api';
import { doctorBriefsApi } from '../services/doctorBriefsApi';
import type {
  CitedStatement,
  DoctorBrief,
  DoctorBriefDashboard,
  EvidenceOrigin,
  SourceRecordReference,
} from '../types/doctorBriefs';

const ORIGIN_LABELS: Record<EvidenceOrigin, string> = {
  patient_reported: 'Patient-reported',
  clinician_documented: 'Clinician-documented',
  extracted_document: 'Extracted document',
  ai_observation: 'AI-generated observation',
};

const STAGE_LABELS: Record<string, string> = {
  retrieve_records: 'Retrieve previous medical records',
  validate_ownership_and_organise_chronology: 'Validate ownership & organise chronology',
  analyse_and_generate_brief: 'Analyse reports collectively & generate Doctor Brief',
  validate_citations_and_safety: 'Validate record citations & medical safety',
};

export const DoctorBriefPage: React.FC = () => {
  const [dashboard, setDashboard] = useState<DoctorBriefDashboard | null>(null);
  const [activeBrief, setActiveBrief] = useState<DoctorBrief | null>(null);
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [approving, setApproving] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [statusNote, setStatusNote] = useState<string | null>(null);
  const [sessionExpired, setSessionExpired] = useState(false);
  const [consultationNotes, setConsultationNotes] = useState('');
  const [selectedRefId, setSelectedRefId] = useState<string | null>(null);
  const [openSections, setOpenSections] = useState<Record<string, boolean>>({
    overview: true,
    history: true,
    current: true,
    medications: true,
    allergies: true,
    labs: true,
    longitudinal: true,
    findings: true,
    questions: true,
    missing: true,
  });

  const handleApiError = useCallback((err: unknown, fallback: string) => {
    if (err instanceof ApiError && err.status === 401) {
      setSessionExpired(true);
      setError('Your session has expired. Please sign in again.');
      return;
    }
    setError(err instanceof Error ? err.message : fallback);
  }, []);

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await doctorBriefsApi.getDashboard();
      setDashboard(data);
      if (data.latest_brief) {
        setActiveBrief(data.latest_brief);
        setConsultationNotes(data.latest_brief.patient_consultation_notes ?? '');
      }
    } catch (err) {
      handleApiError(err, 'Could not load AI Doctor Brief dashboard.');
    } finally {
      setLoading(false);
    }
  }, [handleApiError]);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard]);

  const handleGenerate = async () => {
    setGenerating(true);
    setError(null);
    setStatusNote(null);
    try {
      const generated = await doctorBriefsApi.generateBrief();
      setActiveBrief(generated);
      setConsultationNotes(generated.patient_consultation_notes ?? '');
      setStatusNote(
        generated.status === 'insufficient_data'
          ? 'Generated insufficient-data summary (no stored health records found yet).'
          : `Generated Doctor Brief v${generated.version} from ${generated.records_analysed} stored records. Review and approve before downloading PDF.`,
      );
      const refreshed = await doctorBriefsApi.getDashboard();
      setDashboard(refreshed);
    } catch (err) {
      handleApiError(err, 'Failed to generate Doctor Brief.');
    } finally {
      setGenerating(false);
    }
  };

  const handleSelectVersion = async (briefId: string) => {
    setError(null);
    try {
      const brief = await doctorBriefsApi.getBrief(briefId);
      setActiveBrief(brief);
      setConsultationNotes(brief.patient_consultation_notes ?? '');
      setSelectedRefId(null);
    } catch (err) {
      handleApiError(err, 'Could not load selected brief version.');
    }
  };

  const handleApprove = async () => {
    if (!activeBrief) return;
    setApproving(true);
    setError(null);
    setStatusNote(null);
    try {
      const approved = await doctorBriefsApi.approveBrief(activeBrief.id, consultationNotes);
      setActiveBrief(approved);
      setStatusNote(`Doctor Brief v${approved.version} approved. PDF download is now enabled.`);
      const refreshed = await doctorBriefsApi.getDashboard();
      setDashboard(refreshed);
    } catch (err) {
      handleApiError(err, 'Could not approve Doctor Brief.');
    } finally {
      setApproving(false);
    }
  };

  const handleDownloadPdf = async () => {
    if (!activeBrief) return;
    setDownloading(true);
    setError(null);
    try {
      const blob = await doctorBriefsApi.downloadPdf(activeBrief.id);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `chikitsa-doctor-brief-v${activeBrief.version}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      handleApiError(err, 'Could not download PDF.');
    } finally {
      setDownloading(false);
    }
  };

  const toggleSection = (key: string) => {
    setOpenSections((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const refLookup = new Map<string, SourceRecordReference>(
    (activeBrief?.source_record_references ?? []).map((r) => [r.ref_id, r]),
  );

  const renderCitedList = (label: string, items: CitedStatement[]) => (
    <div className="space-y-1.5">
      <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-600">{label}</h4>
      {items.length === 0 ? (
        <p className="text-sm text-slate-600">None recorded in available records.</p>
      ) : (
        <ul className="space-y-2">
          {items.map((item, idx) => (
            <li key={`${label}-${idx}`} className="rounded border border-slate-200 bg-slate-50 p-2.5 text-sm">
              <p className="text-slate-900">{item.statement}</p>
              <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-slate-700">
                <span className="rounded bg-white px-2 py-0.5 font-medium ring-1 ring-slate-200">
                  {ORIGIN_LABELS[item.evidence_origin]}
                </span>
                {item.date && <span>Date: {item.date}</span>}
                {item.source_ref_ids.map((rid) => (
                  <button
                    key={rid}
                    type="button"
                    onClick={() => setSelectedRefId(rid)}
                    className="rounded bg-emerald-50 px-2 py-0.5 font-mono text-emerald-900 underline hover:bg-emerald-100"
                  >
                    {rid}
                  </button>
                ))}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );

  const renderCollapsible = (key: string, title: string, children: React.ReactNode) => (
    <section className="rounded-lg border border-slate-200 bg-white">
      <button
        type="button"
        aria-expanded={openSections[key]}
        onClick={() => toggleSection(key)}
        className="flex w-full items-center justify-between px-4 py-3 text-left font-semibold text-slate-900 hover:bg-slate-50"
      >
        <span>{title}</span>
        <span className="text-xs text-slate-600">{openSections[key] ? 'Collapse' : 'Expand'}</span>
      </button>
      {openSections[key] && <div className="space-y-4 border-t border-slate-100 p-4">{children}</div>}
    </section>
  );

  const latest = dashboard?.latest_brief;
  const coveredLabel =
    latest?.covered_period_start && latest?.covered_period_end
      ? `${latest.covered_period_start} to ${latest.covered_period_end}`
      : 'Not available yet';

  return (
    <div className="space-y-6">
      <header className="space-y-2">
        <h1 className="text-2xl font-bold text-slate-900">AI Doctor Brief</h1>
        <p className="text-sm text-slate-700">
          Automatically retrieves and analyses your stored prescriptions, lab reports, timeline
          events, and symptom logs chronologically to prepare a doctor-ready consultation brief.
        </p>
        <aside
          role="note"
          aria-label="AI Doctor Brief Disclaimer"
          className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950"
        >
          This Doctor Brief is an AI-generated summary of available records in Chikitsa. It is NOT a
          certified diagnosis, prescription, or official clinician report, and does not replace
          professional medical evaluation.
        </aside>
      </header>

      {sessionExpired && (
        <div role="alert" className="rounded-md border border-rose-300 bg-rose-50 p-3 text-sm text-rose-900">
          Your session has expired. Please sign in again to access your stored medical records.
        </div>
      )}

      {error && (
        <div role="alert" className="rounded-md border border-rose-300 bg-rose-50 p-3 text-sm text-rose-900">
          {error}
        </div>
      )}

      {statusNote && (
        <div role="status" className="rounded-md border border-emerald-300 bg-emerald-50 p-3 text-sm text-emerald-950">
          {statusNote}
        </div>
      )}

      {/* Main Dashboard */}
      <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
            <div className="text-xs text-slate-600">Stored records available</div>
            <div className="mt-1 text-2xl font-bold text-slate-900">
              {loading ? '…' : (dashboard?.available_records_count ?? 0)}
            </div>
          </div>
          <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
            <div className="text-xs text-slate-600">Latest brief date</div>
            <div className="mt-1 text-sm font-semibold text-slate-900">
              {latest ? new Date(latest.generated_at).toLocaleDateString('en-IN') : 'None yet'}
            </div>
          </div>
          <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
            <div className="text-xs text-slate-600">Latest covered period</div>
            <div className="mt-1 text-sm font-semibold text-slate-900">{coveredLabel}</div>
          </div>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-3">
          <button
            type="button"
            disabled={generating || loading}
            onClick={handleGenerate}
            className="rounded-md bg-emerald-700 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-800 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {generating ? 'Retrieving & Analysing Records…' : 'Generate Doctor Brief'}
          </button>
        </div>

        {generating && (
          <div role="status" className="mt-3 rounded-md border border-sky-200 bg-sky-50 p-3 text-sm text-sky-950">
            Running backend workflow: retrieving stored medical records, ordering chronology,
            analysing across records with Gemini, and verifying citations &amp; safety…
          </div>
        )}

        {activeBrief && activeBrief.workflow_stages.length > 0 && !generating && (
          <div className="mt-4 border-t border-slate-100 pt-3">
            <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-600">
              Verified Workflow Execution (v{activeBrief.version})
            </h2>
            <ul className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
              {activeBrief.workflow_stages.map((st) => (
                <li key={st.stage} className="rounded border border-slate-200 bg-slate-50 p-2 text-xs">
                  <span className="font-semibold text-slate-900">
                    [{st.status.toUpperCase()}] {STAGE_LABELS[st.stage] ?? st.stage}
                  </span>
                  <p className="mt-0.5 text-slate-700">{st.detail}</p>
                </li>
              ))}
            </ul>
          </div>
        )}
      </section>

      {/* Active Brief Sections */}
      {activeBrief && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-lg font-bold text-slate-900">
              Doctor Brief v{activeBrief.version}{' '}
              <span className="ml-2 rounded-full border border-slate-300 bg-white px-2.5 py-0.5 text-xs font-medium uppercase">
                {activeBrief.status}
              </span>
            </h2>
          </div>

          {selectedRefId && refLookup.has(selectedRefId) && (
            <div className="rounded-md border border-emerald-300 bg-emerald-50 p-3 text-sm text-emerald-950">
              <div className="flex items-center justify-between">
                <strong>Source Record: {selectedRefId}</strong>
                <button
                  type="button"
                  onClick={() => setSelectedRefId(null)}
                  className="text-xs underline"
                >
                  Close
                </button>
              </div>
              {(() => {
                const ref = refLookup.get(selectedRefId)!;
                return (
                  <p className="mt-1 text-xs">
                    {ref.title_or_label} | Kind: {ref.record_kind} | Date: {ref.event_date ?? 'N/A'} |
                    Status: {ref.verification_status} | Origin: {ORIGIN_LABELS[ref.evidence_origin]}
                  </p>
                );
              })()}
            </div>
          )}

          {activeBrief.generated_content.insufficient_data ? (
            <div className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950">
              {activeBrief.generated_content.insufficient_data_message}
            </div>
          ) : (
            <>
              {renderCollapsible(
                'overview',
                '1. Patient Overview',
                <div className="space-y-2 text-sm text-slate-800">
                  <p>
                    <strong>Context:</strong> {activeBrief.generated_content.patient_overview.patient_context}
                  </p>
                  <p>
                    <strong>Generated:</strong> {activeBrief.generated_content.patient_overview.generated_on} |{' '}
                    <strong>Period:</strong> {activeBrief.generated_content.patient_overview.period_covered}
                  </p>
                  <p>
                    <strong>Records Analysed:</strong>{' '}
                    {Object.entries(activeBrief.generated_content.patient_overview.records_count_by_type)
                      .map(([k, v]) => `${k}: ${v}`)
                      .join(', ')}
                  </p>
                </div>,
              )}

              {renderCollapsible(
                'history',
                '2. Medical History',
                <>
                  {renderCitedList(
                    'Documented Conditions',
                    activeBrief.generated_content.medical_history.documented_conditions,
                  )}
                  {renderCitedList(
                    'Important Health Events',
                    activeBrief.generated_content.medical_history.important_health_events,
                  )}
                  {renderCitedList(
                    'Hospital & Consultation Records',
                    activeBrief.generated_content.medical_history.hospital_or_consultation_records,
                  )}
                </>,
              )}

              {renderCollapsible(
                'current',
                '3. Current Health Status',
                <>
                  {renderCitedList(
                    'Recent Medical Information',
                    activeBrief.generated_content.current_health_status.recent_medical_information,
                  )}
                  {renderCitedList(
                    'Recent Reported Symptoms',
                    activeBrief.generated_content.current_health_status.recent_reported_symptoms,
                  )}
                  {renderCitedList(
                    'Unresolved Health Concerns',
                    activeBrief.generated_content.current_health_status.unresolved_health_concerns,
                  )}
                </>,
              )}

              {renderCollapsible(
                'medications',
                '4. Medication History',
                <>
                  <p className="rounded bg-slate-100 p-2 text-xs text-slate-800">
                    {activeBrief.generated_content.medication_history.active_status_note}
                  </p>
                  {renderCitedList(
                    'Confirmed Medications',
                    activeBrief.generated_content.medication_history.confirmed_medications,
                  )}
                  {renderCitedList(
                    'Prescription Details',
                    activeBrief.generated_content.medication_history.prescription_details,
                  )}
                  {renderCitedList(
                    'Medication Changes',
                    activeBrief.generated_content.medication_history.medication_changes,
                  )}
                </>,
              )}

              {renderCollapsible(
                'allergies',
                '5. Allergy Information',
                <>
                  <p className="text-sm text-slate-800">
                    {activeBrief.generated_content.allergy_information.allergy_status_note}
                  </p>
                  {renderCitedList(
                    'Documented Allergies',
                    activeBrief.generated_content.allergy_information.documented_allergies,
                  )}
                </>,
              )}

              {renderCollapsible(
                'labs',
                '6. Laboratory & Diagnostic Report Analysis',
                activeBrief.generated_content.laboratory_and_diagnostic_analysis.results.length === 0 ? (
                  <p className="text-sm text-slate-600">
                    {activeBrief.generated_content.laboratory_and_diagnostic_analysis.summary_note ||
                      'No laboratory results found.'}
                  </p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-sm">
                      <thead>
                        <tr className="border-b border-slate-200 text-xs text-slate-600">
                          <th className="py-1.5 pr-3">Test</th>
                          <th className="py-1.5 pr-3">Value</th>
                          <th className="py-1.5 pr-3">Ref Range</th>
                          <th className="py-1.5 pr-3">Date</th>
                          <th className="py-1.5 pr-3">Comparison / Notes</th>
                        </tr>
                      </thead>
                      <tbody>
                        {activeBrief.generated_content.laboratory_and_diagnostic_analysis.results.map(
                          (lab, idx) => (
                            <tr key={`${lab.test_name}-${idx}`} className="border-b border-slate-100">
                              <td className="py-2 pr-3 font-medium">{lab.test_name}</td>
                              <td className="py-2 pr-3">
                                {lab.value} {lab.unit ?? ''}
                              </td>
                              <td className="py-2 pr-3">{lab.reference_range ?? '—'}</td>
                              <td className="py-2 pr-3">{lab.test_date ?? '—'}</td>
                              <td className="py-2 pr-3 text-xs text-slate-700">
                                {lab.comparable_previous_result && (
                                  <div>Prev: {lab.comparable_previous_result}</div>
                                )}
                                {lab.change_summary && <div>{lab.change_summary}</div>}
                                {lab.comparability_note && (
                                  <div className="text-amber-900">{lab.comparability_note}</div>
                                )}
                              </td>
                            </tr>
                          ),
                        )}
                      </tbody>
                    </table>
                  </div>
                ),
              )}

              {renderCollapsible(
                'longitudinal',
                '7. Longitudinal Health Analysis',
                <>
                  {renderCitedList(
                    'Chronological Events',
                    activeBrief.generated_content.longitudinal_health_analysis.chronological_events,
                  )}
                  {renderCitedList(
                    'Recurring Symptoms',
                    activeBrief.generated_content.longitudinal_health_analysis.recurring_symptoms,
                  )}
                  {renderCitedList(
                    'Comparable Lab Trends',
                    activeBrief.generated_content.longitudinal_health_analysis.comparable_lab_trends,
                  )}
                  {renderCitedList(
                    'Chronological Patterns (Non-Causal)',
                    activeBrief.generated_content.longitudinal_health_analysis.chronological_patterns,
                  )}
                </>,
              )}

              {renderCollapsible(
                'findings',
                '8. Important Findings for Doctor Review',
                activeBrief.generated_content.important_findings_for_doctor_review.length === 0 ? (
                  <p className="text-sm text-slate-600">No specific findings highlighted.</p>
                ) : (
                  <ul className="space-y-2 text-sm">
                    {activeBrief.generated_content.important_findings_for_doctor_review.map((f, i) => (
                      <li key={i} className="rounded border border-slate-200 bg-slate-50 p-2.5">
                        <p className="font-medium text-slate-900">{f.finding}</p>
                        <p className="mt-1 text-xs text-slate-700">{f.relevance}</p>
                        <div className="mt-1 flex flex-wrap gap-2 text-xs">
                          <span>{ORIGIN_LABELS[f.evidence_origin]}</span>
                          {f.source_ref_ids.map((rid) => (
                            <button
                              key={rid}
                              type="button"
                              onClick={() => setSelectedRefId(rid)}
                              className="font-mono text-emerald-900 underline"
                            >
                              {rid}
                            </button>
                          ))}
                        </div>
                      </li>
                    ))}
                  </ul>
                ),
              )}

              {renderCollapsible(
                'questions',
                '9. Questions to Discuss With the Doctor',
                activeBrief.generated_content.questions_to_discuss_with_doctor.length === 0 ? (
                  <p className="text-sm text-slate-600">None generated.</p>
                ) : (
                  <ul className="space-y-2 text-sm">
                    {activeBrief.generated_content.questions_to_discuss_with_doctor.map((q, i) => (
                      <li key={i} className="rounded border border-slate-200 bg-slate-50 p-2.5">
                        <p className="font-medium text-slate-900">{q.question}</p>
                        <p className="mt-0.5 text-xs text-slate-700">{q.rationale}</p>
                      </li>
                    ))}
                  </ul>
                ),
              )}

              {renderCollapsible(
                'missing',
                '10. Missing or Unverified Information',
                <ul className="list-disc space-y-1 pl-5 text-sm text-slate-800">
                  {activeBrief.generated_content.missing_or_unverified_information.map((m, i) => (
                    <li key={i}>{m}</li>
                  ))}
                </ul>,
              )}

              {/* Consultation Notes, Approval, & PDF Export */}
              <section className="rounded-lg border border-slate-200 bg-white p-5 space-y-3">
                <label htmlFor="consultation-notes-input" className="block text-sm font-medium text-slate-900">
                  Personal consultation notes (included in approved PDF)
                </label>
                <textarea
                  id="consultation-notes-input"
                  rows={3}
                  maxLength={4000}
                  value={consultationNotes}
                  onChange={(e) => setConsultationNotes(e.target.value)}
                  placeholder="Add questions or notes you want included when you meet your doctor."
                  className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900"
                />
                <div className="flex flex-wrap gap-3">
                  <button
                    type="button"
                    disabled={approving}
                    onClick={handleApprove}
                    className="rounded-md bg-emerald-700 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-800 disabled:opacity-50"
                  >
                    {approving
                      ? 'Approving…'
                      : activeBrief.status === 'approved'
                        ? 'Update Notes & Re-approve'
                        : 'Approve Doctor Brief'}
                  </button>

                  <button
                    type="button"
                    disabled={downloading || activeBrief.status !== 'approved'}
                    onClick={handleDownloadPdf}
                    className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-900 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {downloading ? 'Preparing PDF…' : 'Download Approved PDF'}
                  </button>
                </div>
              </section>
            </>
          )}
        </div>
      )}

      {/* Versioned Previous Briefs */}
      <section className="rounded-lg border border-slate-200 bg-white p-5">
        <h2 className="text-base font-semibold text-slate-900">Previous Brief Versions</h2>
        {!dashboard || dashboard.briefs.length === 0 ? (
          <p className="mt-2 text-sm text-slate-600">No briefs generated yet.</p>
        ) : (
          <ul className="mt-3 space-y-2">
            {dashboard.briefs.map((item) => (
              <li
                key={item.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded border border-slate-200 p-3 text-sm"
              >
                <div>
                  <strong>Version {item.version}</strong> ({item.status}) —{' '}
                  {item.records_analysed} records | Generated{' '}
                  {new Date(item.generated_at).toLocaleString('en-IN')}
                </div>
                <button
                  type="button"
                  onClick={() => void handleSelectVersion(item.id)}
                  className="rounded border border-slate-300 px-3 py-1 text-xs font-medium text-slate-800 hover:bg-slate-100"
                >
                  Open v{item.version}
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
};
