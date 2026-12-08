import React, { useState } from 'react';
import { ConsentGateModal } from '../components/ConsentGateModal';
import { chikitsaApi } from '../services/api';
import { publicEnv } from '../services/env';

export const DashboardPage: React.FC = () => {
  const [hasConsent, setHasConsent] = useState(false);
  const [showConsentModal, setShowConsentModal] = useState(false);
  const [docType, setDocType] = useState('prescription');
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);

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
      setMessage(`Uploaded safely. Background extraction job queued: ${resp.job_id}`);
      setSelectedFile(null);
    } catch (err) {
      setMessage(err instanceof Error ? err.message : 'Upload failed.');
    } finally {
      setUploading(false);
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

          <button
            type="submit"
            disabled={uploading}
            className="rounded-md bg-emerald-700 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-800 disabled:opacity-50"
          >
            {uploading ? 'Uploading…' : hasConsent ? 'Upload & Queue Extraction' : 'Review Consent & Upload'}
          </button>
        </form>

        {message && (
          <p role="status" className="mt-4 rounded-md bg-slate-100 p-3 text-sm text-slate-900">
            {message}
          </p>
        )}
      </section>
    </div>
  );
};
