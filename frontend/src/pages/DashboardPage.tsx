import React, { useCallback, useEffect, useState } from 'react';
import { ConsentGateModal } from '../components/ConsentGateModal';
import {
  chikitsaApi,
  type DocumentItem,
  type ReminderItem,
  type TimelineItem,
} from '../services/api';
import { publicEnv } from '../services/env';

export const DashboardPage: React.FC = () => {
  const [hasConsent, setHasConsent] = useState(false);
  const [showConsentModal, setShowConsentModal] = useState(false);
  const [docType, setDocType] = useState('prescription');
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [lastJobId, setLastJobId] = useState<string | null>(null);

  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [reminders, setReminders] = useState<ReminderItem[]>([]);
  const [timeline, setTimeline] = useState<TimelineItem[]>([]);

  // Follow-up appointment reminder creation state
  const [reminderTitle, setReminderTitle] = useState('');
  const [reminderSchedule, setReminderSchedule] = useState<'follow_up' | 'daily' | 'weekly' | 'custom'>(
    'follow_up',
  );
  const [reminderDueAt, setReminderDueAt] = useState('');
  const [creatingReminder, setCreatingReminder] = useState(false);

  const loadDashboardData = useCallback(async () => {
    try {
      const [consents, docsRes, remRes, timeRes] = await Promise.all([
        chikitsaApi.listConsents(),
        chikitsaApi.listDocuments(),
        chikitsaApi.listReminders(),
        chikitsaApi.listTimeline(),
      ]);
      const uploadGranted = consents.some(
        (c) => c.consent_type === 'document_upload' && c.granted && !c.withdrawn_at,
      );
      const aiGranted = consents.some(
        (c) => c.consent_type === 'ai_processing' && c.granted && !c.withdrawn_at,
      );
      setHasConsent(uploadGranted && aiGranted);
      setDocuments(docsRes.items);
      setReminders(remRes.items);
      setTimeline(timeRes.items);
    } catch {
      // Unauthenticated / offline unit test environments leave empty lists silently
    }
  }, []);

  useEffect(() => {
    void loadDashboardData();
  }, [loadDashboardData]);

  const recordRequiredConsents = async () => {
    await chikitsaApi.recordConsent({
      consent_type: 'document_upload',
      consent_version: publicEnv.consentVersion,
      privacy_policy_version: publicEnv.privacyPolicyVersion,
      terms_version: publicEnv.termsVersion,
      granted: true,
      purpose: 'Store uploaded personal health documents privately in India.',
      ai_provider_disclosed: true,
    });
    await chikitsaApi.recordConsent({
      consent_type: 'ai_processing',
      consent_version: publicEnv.consentVersion,
      privacy_policy_version: publicEnv.privacyPolicyVersion,
      terms_version: publicEnv.termsVersion,
      granted: true,
      purpose: 'Extract structured fields via backend Gemini API for user review.',
      ai_provider_disclosed: true,
    });
    setHasConsent(true);
    setShowConsentModal(false);
    setMessage('Consent recorded. You may now upload a health document.');
  };

  const handleUploadSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!hasConsent) {
      setShowConsentModal(true);
      return;
    }
    if (!selectedFile) {
      setMessage('Please choose a JPEG, PNG, or PDF file to upload.');
      return;
    }
    setUploading(true);
    setMessage(null);
    try {
      const resp = await chikitsaApi.uploadDocument(selectedFile, docType);
      setLastJobId(resp.job_id);
      setMessage(`Uploaded safely. Background extraction job queued: ${resp.job_id}`);
      setSelectedFile(null);
      await loadDashboardData();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : 'Upload failed.');
    } finally {
      setUploading(false);
    }
  };

  const handleCheckJobStatus = async () => {
    if (!lastJobId) return;
    try {
      const job = await chikitsaApi.getJobStatus(lastJobId);
      setMessage(
        job.error_message
          ? `Extraction job ${job.status}: ${job.error_message}`
          : `Extraction job status: ${job.status}`,
      );
      await loadDashboardData();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : 'Unable to check job status.');
    }
  };

  const handleCreateReminder = async (e: React.FormEvent) => {
    e.preventDefault();
    const title = reminderTitle.trim();
    if (!title || !reminderDueAt) {
      setMessage('Enter a reminder title and due date/time.');
      return;
    }
    setCreatingReminder(true);
    setMessage(null);
    try {
      await chikitsaApi.createReminder({
        title,
        schedule_type: reminderSchedule,
        due_at: new Date(reminderDueAt).toISOString(),
      });
      setReminderTitle('');
      setReminderDueAt('');
      setMessage('Follow-up reminder saved. You can now link it in Hospital Reminders.');
      await loadDashboardData();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : 'Unable to save reminder.');
    } finally {
      setCreatingReminder(false);
    }
  };

  return (
    <div className="space-y-6">
      {showConsentModal && (
        <ConsentGateModal
          context="first_upload"
          onAccept={recordRequiredConsents}
          onDecline={() => setShowConsentModal(false)}
        />
      )}

      <section className="rounded-lg border border-slate-200 bg-white p-6">
        <h1 className="text-xl font-bold text-slate-900">Upload Health Document</h1>
        <p className="mt-1 text-sm text-slate-700">
          Accepted formats: JPEG, PNG, PDF (max 10 MB). AI extraction stays unverified until you
          confirm it.
        </p>

        <form onSubmit={handleUploadSubmit} className="mt-4 space-y-4">
          <div>
            <label htmlFor="doc-type-select" className="block text-sm font-medium text-slate-900">
              Document category
            </label>
            <select
              id="doc-type-select"
              value={docType}
              onChange={(e) => setDocType(e.target.value)}
              className="mt-1 w-full max-w-xs rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
            >
              <option value="prescription">Prescription</option>
              <option value="lab_report">Lab Report</option>
              <option value="bill">Medical Bill</option>
              <option value="discharge_summary">Discharge Summary</option>
              <option value="other">Other</option>
            </select>
          </div>

          <div>
            <label htmlFor="health-file-input" className="block text-sm font-medium text-slate-900">
              Select file or capture with camera
            </label>
            <input
              id="health-file-input"
              type="file"
              accept="image/jpeg,image/png,application/pdf"
              capture="environment"
              onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
              className="mt-1 block w-full max-w-md text-sm text-slate-800 file:mr-3 file:rounded-md file:border file:border-slate-300 file:bg-slate-100 file:px-3 file:py-1.5 file:text-sm file:font-medium"
            />
          </div>

          <div className="flex flex-wrap gap-3">
            <button
              type="submit"
              disabled={uploading}
              className="rounded-md bg-emerald-700 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-800 disabled:opacity-50"
            >
              {uploading ? 'Uploading…' : hasConsent ? 'Upload & Queue Extraction' : 'Review Consent & Upload'}
            </button>
            {lastJobId && (
              <button
                type="button"
                onClick={() => void handleCheckJobStatus()}
                className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-100"
              >
                Check Extraction Status
              </button>
            )}
          </div>
        </form>

        {message && (
          <p role="status" className="mt-4 rounded-md bg-slate-100 p-3 text-sm text-slate-900">
            {message}
          </p>
        )}
      </section>

      {/* Follow-up Appointment Reminders */}
      <section className="rounded-lg border border-slate-200 bg-white p-6 space-y-4">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">
            Medication &amp; Follow-Up Appointment Reminders
          </h2>
          <p className="mt-1 text-xs text-slate-600">
            Create follow-up appointments here and link them to hospitals in the Hospital Reminders tab.
          </p>
        </div>

        <form onSubmit={handleCreateReminder} className="grid grid-cols-1 gap-3 sm:grid-cols-4">
          <div className="sm:col-span-2">
            <label htmlFor="reminder-title-input" className="block text-xs font-medium text-slate-800">
              Reminder / Appointment title
            </label>
            <input
              id="reminder-title-input"
              type="text"
              maxLength={160}
              required
              value={reminderTitle}
              onChange={(e) => setReminderTitle(e.target.value)}
              placeholder="e.g. Cardiology Follow-up Visit"
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900"
            />
          </div>
          <div>
            <label htmlFor="reminder-type-select" className="block text-xs font-medium text-slate-800">
              Schedule type
            </label>
            <select
              id="reminder-type-select"
              value={reminderSchedule}
              onChange={(e) =>
                setReminderSchedule(e.target.value as 'follow_up' | 'daily' | 'weekly' | 'custom')
              }
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
            >
              <option value="follow_up">Follow-up</option>
              <option value="daily">Daily</option>
              <option value="weekly">Weekly</option>
              <option value="custom">Custom</option>
            </select>
          </div>
          <div>
            <label htmlFor="reminder-due-input" className="block text-xs font-medium text-slate-800">
              Date &amp; time
            </label>
            <input
              id="reminder-due-input"
              type="datetime-local"
              required
              value={reminderDueAt}
              onChange={(e) => setReminderDueAt(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900"
            />
          </div>
          <div className="sm:col-span-4">
            <button
              type="submit"
              disabled={creatingReminder}
              className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
            >
              {creatingReminder ? 'Saving…' : 'Add Follow-up Reminder'}
            </button>
          </div>
        </form>

        {reminders.length > 0 && (
          <ul className="space-y-2 text-xs">
            {reminders.map((r) => (
              <li
                key={r.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded border border-slate-200 bg-slate-50 px-3 py-2"
              >
                <span className="font-medium text-slate-900">{r.title}</span>
                <span className="text-slate-600">
                  {r.schedule_type} | Due {new Date(r.due_at).toLocaleString('en-IN')} ({r.status})
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* Uploaded Documents & Verified Timeline */}
      <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
        <section className="rounded-lg border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-slate-900">
              Uploaded Documents ({documents.length})
            </h2>
            <button
              type="button"
              onClick={() => void loadDashboardData()}
              className="rounded border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
            >
              Refresh
            </button>
          </div>
          {documents.length === 0 ? (
            <p className="mt-2 text-xs text-slate-600">No health documents uploaded yet.</p>
          ) : (
            <ul className="mt-3 space-y-2 text-xs">
              {documents.map((doc) => (
                <li key={doc.id} className="rounded border border-slate-200 p-2.5">
                  <div className="font-medium text-slate-900">
                    {doc.original_filename_sanitized}
                  </div>
                  <div className="text-slate-600">
                    {doc.document_type} | Status: {doc.extraction_status} |{' '}
                    {new Date(doc.uploaded_at).toLocaleString('en-IN')}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="rounded-lg border border-slate-200 bg-white p-5">
          <h2 className="text-base font-semibold text-slate-900">
            Verified Health Timeline ({timeline.length})
          </h2>
          {timeline.length === 0 ? (
            <p className="mt-2 text-xs text-slate-600">No verified timeline events yet.</p>
          ) : (
            <ul className="mt-3 space-y-2 text-xs">
              {timeline.map((ev) => (
                <li key={ev.id} className="rounded border border-slate-200 p-2.5">
                  <div className="font-medium text-slate-900">{ev.title}</div>
                  {ev.summary_text && <p className="text-slate-600">{ev.summary_text}</p>}
                  <div className="text-slate-500">
                    {ev.event_type} | {ev.event_date || 'Date unspecified'}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
};
