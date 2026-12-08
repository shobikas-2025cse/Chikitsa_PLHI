import React, { useState } from 'react';
import { publicEnv } from '../services/env';

interface ConsentGateModalProps {
  context: 'signup' | 'first_upload';
  onAccept: () => Promise<void> | void;
  onDecline?: () => void;
}

export const ConsentGateModal: React.FC<ConsentGateModalProps> = ({
  context,
  onAccept,
  onDecline,
}) => {
  const [checkedUpload, setCheckedUpload] = useState(false);
  const [checkedAi, setCheckedAi] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const canSubmit = checkedUpload && checkedAi && !submitting;

  const handleConfirm = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canSubmit) return;
    setSubmitting(true);
    try {
      await onAccept();
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <section
      role="dialog"
      aria-modal="true"
      aria-labelledby="consent-heading"
      className="rounded-lg border border-slate-300 bg-white p-6 shadow-sm"
    >
      <h2 id="consent-heading" className="text-lg font-semibold text-slate-900">
        {context === 'signup'
          ? 'Consent to Collect & Store Health Records (DPDP Act 2023)'
          : 'Consent Before First Document Upload & AI Extraction (DPDP Act 2023)'}
      </h2>
      <p className="mt-2 text-sm text-slate-700">
        Version: <code>{publicEnv.consentVersion}</code>
      </p>

      <dl className="mt-4 space-y-2 text-sm text-slate-800">
        <div>
          <dt className="font-semibold">What is collected:</dt>
          <dd>Uploaded prescriptions, lab reports, medical bills, and user-verified timeline entries.</dd>
        </div>
        <div>
          <dt className="font-semibold">Why it is collected:</dt>
          <dd>To organise your longitudinal health timeline, reminders, and doctor-ready summaries.</dd>
        </div>
        <div>
          <dt className="font-semibold">Where & how long it is kept:</dt>
          <dd>
            Stored privately in India (Mumbai region) until you delete records or delete your account
            (default retention policy: up to 5 years unless deleted sooner).
          </dd>
        </div>
        <div>
          <dt className="font-semibold">Who it is shared with (including AI provider):</dt>
          <dd>
            Files are sent securely from our backend to Google Gemini API (paid API tier; not used for
            model training once confirmed) solely to extract structured text for your review. Shared
            doctor links are created only when you explicitly generate one.
          </dd>
        </div>
      </dl>

      <form onSubmit={handleConfirm} className="mt-5 space-y-3">
        <label className="flex items-start gap-2 text-sm text-slate-900">
          <input
            type="checkbox"
            checked={checkedUpload}
            onChange={(e) => setCheckedUpload(e.target.checked)}
            className="mt-1 h-4 w-4 rounded border-slate-400"
          />
          <span>
            I consent to Chikitsa storing my uploaded health documents in private India storage for
            personal health record organisation.
          </span>
        </label>

        <label className="flex items-start gap-2 text-sm text-slate-900">
          <input
            type="checkbox"
            checked={checkedAi}
            onChange={(e) => setCheckedAi(e.target.checked)}
            className="mt-1 h-4 w-4 rounded border-slate-400"
          />
          <span>
            I consent to backend-only AI extraction via Google Gemini API, and I understand I must
            verify extracted values before they enter my timeline or alerts.
          </span>
        </label>

        <div className="flex flex-wrap gap-3 pt-2">
          <button
            type="submit"
            disabled={!canSubmit}
            className="rounded-md bg-emerald-700 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-800 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {submitting ? 'Recording consent…' : 'Give Informed Consent & Continue'}
          </button>
          {onDecline && (
            <button
              type="button"
              onClick={onDecline}
              className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-100"
            >
              Decline
            </button>
          )}
        </div>
      </form>
    </section>
  );
};
