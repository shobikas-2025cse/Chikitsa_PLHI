import React, { useState } from 'react';
import type { SymptomLog } from '../../types/symptoms';
import { SymptomCard } from './SymptomCard';

interface SymptomHistoryProps {
  entries: SymptomLog[];
  total: number;
  loading: boolean;
  loadingMore: boolean;
  error: string | null;
  onRetry: () => void;
  onLoadMore: () => void;
  onEdit: (entry: SymptomLog) => void;
  onConfirmDelete: (id: string) => Promise<void>;
}

export const SymptomHistory: React.FC<SymptomHistoryProps> = ({
  entries,
  total,
  loading,
  loadingMore,
  error,
  onRetry,
  onLoadMore,
  onEdit,
  onConfirmDelete,
}) => {
  const [pendingDelete, setPendingDelete] = useState<SymptomLog | null>(null);
  const [deleting, setDeleting] = useState(false);

  const handleConfirm = async () => {
    if (!pendingDelete) return;
    setDeleting(true);
    try {
      await onConfirmDelete(pendingDelete.id);
      setPendingDelete(null);
    } finally {
      setDeleting(false);
    }
  };

  return (
    <section aria-label="Symptom history" className="space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold text-slate-900">
          Symptom History <span className="text-sm font-normal text-slate-600">({total})</span>
        </h2>
      </div>

      {pendingDelete && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="delete-symptom-dialog-title"
          className="rounded-lg border border-rose-300 bg-rose-50 p-4"
        >
          <h3 id="delete-symptom-dialog-title" className="text-sm font-semibold text-rose-950">
            Confirm deletion
          </h3>
          <p className="mt-1 text-sm text-rose-900">
            Are you sure you want to delete this entry ({pendingDelete.symptom_name})? This action
            cannot be undone.
          </p>
          <div className="mt-3 flex gap-2">
            <button
              type="button"
              disabled={deleting}
              onClick={handleConfirm}
              className="rounded-md bg-rose-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-800 disabled:opacity-50"
            >
              {deleting ? 'Deleting…' : 'Yes, delete entry'}
            </button>
            <button
              type="button"
              disabled={deleting}
              onClick={() => setPendingDelete(null)}
              className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-100"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {loading && (
        <p role="status" className="rounded-md border border-slate-200 bg-white p-6 text-sm text-slate-700">
          Loading your symptom records…
        </p>
      )}

      {!loading && error && (
        <div role="alert" className="rounded-md border border-rose-300 bg-rose-50 p-4 text-sm text-rose-900">
          <p>{error}</p>
          <button
            type="button"
            onClick={onRetry}
            className="mt-2 rounded border border-rose-400 bg-white px-3 py-1 text-xs font-medium text-rose-900 hover:bg-rose-100"
          >
            Retry
          </button>
        </div>
      )}

      {!loading && !error && entries.length === 0 && (
        <div className="rounded-lg border border-dashed border-slate-300 bg-white p-6 text-center text-sm text-slate-700">
          No symptom entries match the current filters yet.
        </div>
      )}

      {!loading && !error && entries.length > 0 && (
        <div className="space-y-3">
          {entries.map((item) => (
            <SymptomCard
              key={item.id}
              entry={item}
              onEdit={onEdit}
              onRequestDelete={setPendingDelete}
            />
          ))}
        </div>
      )}

      {!loading && entries.length < total && (
        <div className="pt-2 text-center">
          <button
            type="button"
            disabled={loadingMore}
            onClick={onLoadMore}
            className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-900 hover:bg-slate-100 disabled:opacity-50"
          >
            {loadingMore ? 'Loading more…' : 'Load more'}
          </button>
        </div>
      )}
    </section>
  );
};
