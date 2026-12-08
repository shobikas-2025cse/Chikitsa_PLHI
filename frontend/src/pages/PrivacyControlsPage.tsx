import React, { useState } from 'react';
import { chikitsaApi } from '../services/api';

export const PrivacyControlsPage: React.FC = () => {
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [confirmText, setConfirmText] = useState('');
  const [busy, setBusy] = useState(false);

  const handleExport = async () => {
    setBusy(true);
    setStatusMessage(null);
    try {
      const payload = await chikitsaApi.exportData();
      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = 'chikitsa-health-export.json';
      anchor.click();
      URL.revokeObjectURL(url);
      setStatusMessage('Data export downloaded.');
    } catch (err) {
      setStatusMessage(err instanceof Error ? err.message : 'Unable to export data.');
    } finally {
      setBusy(false);
    }
  };

  const handleWithdrawAi = async () => {
    setBusy(true);
    setStatusMessage(null);
    try {
      await chikitsaApi.withdrawConsent('ai_processing');
      setStatusMessage('AI processing consent withdrawn.');
    } catch (err) {
      setStatusMessage(err instanceof Error ? err.message : 'Unable to withdraw consent.');
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteAccount = async (e: React.FormEvent) => {
    e.preventDefault();
    if (confirmText !== 'DELETE MY ACCOUNT') return;
    setBusy(true);
    setStatusMessage(null);
    try {
      await chikitsaApi.deleteAccount();
      setStatusMessage('Your account, database records, and uploaded files have been deleted.');
      setConfirmText('');
    } catch (err) {
      setStatusMessage(err instanceof Error ? err.message : 'Unable to delete account.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="space-y-6 rounded-lg border border-slate-200 bg-white p-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Privacy &amp; Data Controls</h1>
        <p className="mt-1 text-sm text-slate-700">
          Exercise your rights to export your records, withdraw AI consent, or permanently erase
          your account and stored files.
        </p>
      </div>

      {statusMessage && (
        <div role="status" className="rounded-md border border-slate-300 bg-slate-100 p-3 text-sm text-slate-900">
          {statusMessage}
        </div>
      )}

      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          onClick={handleExport}
          disabled={busy}
          className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
        >
          Export My Data (JSON)
        </button>

        <button
          type="button"
          onClick={handleWithdrawAi}
          disabled={busy}
          className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-900 hover:bg-slate-100 disabled:opacity-50"
        >
          Withdraw AI Processing Consent
        </button>
      </div>

      <form onSubmit={handleDeleteAccount} className="space-y-3 border-t border-slate-200 pt-4">
        <h2 className="text-base font-semibold text-rose-900">Delete Account &amp; All Data</h2>
        <p className="text-sm text-slate-700">
          Type <code>DELETE MY ACCOUNT</code> below to permanently remove all database records and
          uploaded files.
        </p>
        <label htmlFor="delete-confirm-input" className="block text-sm font-medium text-slate-900">
          Confirmation phrase
        </label>
        <input
          id="delete-confirm-input"
          type="text"
          value={confirmText}
          onChange={(e) => setConfirmText(e.target.value)}
          placeholder="DELETE MY ACCOUNT"
          className="w-full max-w-sm rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900"
        />
        <div>
          <button
            type="submit"
            disabled={busy || confirmText !== 'DELETE MY ACCOUNT'}
            className="rounded-md bg-rose-700 px-4 py-2 text-sm font-medium text-white hover:bg-rose-800 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Permanently Delete My Account
          </button>
        </div>
      </form>
    </section>
  );
};
