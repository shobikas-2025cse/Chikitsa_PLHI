import React, { useState } from 'react';
import type { SeverityLevel, SymptomLog } from '../../types/symptoms';

interface SymptomCardProps {
  entry: SymptomLog;
  onEdit: (entry: SymptomLog) => void;
  onRequestDelete: (entry: SymptomLog) => void;
}

const SEVERITY_BADGE: Record<SeverityLevel, { label: string; symbol: string; classes: string }> = {
  mild: {
    label: 'Mild',
    symbol: '○',
    classes: 'border-emerald-300 bg-emerald-50 text-emerald-900',
  },
  moderate: {
    label: 'Moderate',
    symbol: '◐',
    classes: 'border-amber-300 bg-amber-50 text-amber-950',
  },
  severe: {
    label: 'Severe',
    symbol: '▲',
    classes: 'border-rose-300 bg-rose-50 text-rose-950',
  },
};

function formatOccurred(iso: string, timeKnown: boolean): string {
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso;
  if (!timeKnown) {
    return dt.toLocaleDateString('en-IN', { year: 'numeric', month: 'short', day: 'numeric' });
  }
  return dt.toLocaleString('en-IN', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export const SymptomCard: React.FC<SymptomCardProps> = ({ entry, onEdit, onRequestDelete }) => {
  const [expanded, setExpanded] = useState(false);
  const badge = SEVERITY_BADGE[entry.severity];

  return (
    <article className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-base font-semibold text-slate-900">{entry.symptom_name}</h3>
            <span
              className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium ${badge.classes}`}
            >
              <span aria-hidden="true">{badge.symbol}</span>
              <span>{badge.label}</span>
            </span>
            {entry.entry_type === 'possible_side_effect' && (
              <span className="inline-flex items-center rounded-full border border-indigo-300 bg-indigo-50 px-2.5 py-0.5 text-xs font-medium text-indigo-950">
                User-reported possible side effect
              </span>
            )}
          </div>

          <p className="text-xs text-slate-600">
            Occurred: {formatOccurred(entry.occurred_at, entry.time_known)}
            {!entry.time_known && ' (date only)'}
          </p>

          {entry.related_medication_name && (
            <p className="text-xs text-slate-700">
              Related medicine: <strong>{entry.related_medication_name}</strong>
              {entry.medication_is_active === false && (
                <span className="ml-1.5 rounded bg-slate-100 px-1.5 py-0.5 text-slate-700">
                  no longer in your confirmed medicines
                </span>
              )}
            </p>
          )}
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setExpanded((prev) => !prev)}
            aria-expanded={expanded}
            className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-800 hover:bg-slate-100"
          >
            {expanded ? 'Hide details' : 'View details'}
          </button>
          <button
            type="button"
            onClick={() => onEdit(entry)}
            className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-800 hover:bg-slate-100"
          >
            Edit
          </button>
          <button
            type="button"
            onClick={() => onRequestDelete(entry)}
            className="rounded-md border border-rose-300 bg-white px-2.5 py-1 text-xs font-medium text-rose-800 hover:bg-rose-50"
          >
            Delete
          </button>
        </div>
      </div>

      {expanded && (
        <div className="mt-3 space-y-2 border-t border-slate-100 pt-3 text-sm text-slate-800">
          {entry.entry_type === 'possible_side_effect' && (
            <p className="text-xs font-medium text-indigo-900">User-reported possible side effect</p>
          )}
          <div>
            <span className="font-medium text-slate-900">Description: </span>
            <span>{entry.description || 'None provided'}</span>
          </div>
          {entry.notes && (
            <div>
              <span className="font-medium text-slate-900">Notes: </span>
              <span>{entry.notes}</span>
            </div>
          )}
        </div>
      )}
    </article>
  );
};
