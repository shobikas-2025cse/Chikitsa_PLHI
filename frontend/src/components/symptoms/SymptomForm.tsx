import React, { useEffect, useState } from 'react';
import type {
  ConfirmedMedicationOption,
  EntryType,
  SeverityLevel,
  SymptomLog,
  SymptomOrganiseResult,
  SymptomPayload,
} from '../../types/symptoms';
import { evaluateInstantSafetyNotice } from '../../utils/urgentSymptoms';
import { SeveritySelector } from './SeveritySelector';

interface SymptomFormProps {
  confirmedMedications: ConfirmedMedicationOption[];
  editingEntry: SymptomLog | null;
  submitting: boolean;
  errorMessage: string | null;
  onSubmit: (payload: SymptomPayload) => Promise<boolean>;
  onCancelEdit: () => void;
  onOrganiseNotes?: (freeText: string) => Promise<SymptomOrganiseResult>;
  showAiOrganise?: boolean;
}

function toLocalDateInput(isoString: string): string {
  const d = new Date(isoString);
  if (Number.isNaN(d.getTime())) return new Date().toISOString().slice(0, 10);
  const year = d.getFullYear();
  const month = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}

function toLocalTimeInput(isoString: string, timeKnown: boolean): string {
  if (!timeKnown) return '';
  const d = new Date(isoString);
  if (Number.isNaN(d.getTime())) return '';
  const hh = String(d.getHours()).padStart(2, '0');
  const mm = String(d.getMinutes()).padStart(2, '0');
  return `${hh}:${mm}`;
}

function buildOccurredAtIso(dateValue: string, timeValue: string): { iso: string; timeKnown: boolean } {
  const trimmedTime = timeValue.trim();
  if (!trimmedTime) {
    // Store 12:00 in user's local timezone (clamped to now if logging today before noon) and mark time_known = false
    const localNoon = new Date(`${dateValue}T12:00:00`);
    const now = new Date();
    const chosen =
      dateValue === toLocalDateInput(now.toISOString()) && localNoon.getTime() > now.getTime()
        ? now
        : localNoon;
    return { iso: chosen.toISOString(), timeKnown: false };
  }
  const localExact = new Date(`${dateValue}T${trimmedTime}:00`);
  return { iso: localExact.toISOString(), timeKnown: true };
}

export const SymptomForm: React.FC<SymptomFormProps> = ({
  confirmedMedications,
  editingEntry,
  submitting,
  errorMessage,
  onSubmit,
  onCancelEdit,
  onOrganiseNotes,
  showAiOrganise = false,
}) => {
  const todayStr = toLocalDateInput(new Date().toISOString());

  const [symptomName, setSymptomName] = useState('');
  const [description, setDescription] = useState('');
  const [severity, setSeverity] = useState<SeverityLevel>('mild');
  const [occurredDate, setOccurredDate] = useState(todayStr);
  const [occurredTime, setOccurredTime] = useState('');
  const [entryType, setEntryType] = useState<EntryType>('symptom');
  const [medicationId, setMedicationId] = useState('');
  const [notes, setNotes] = useState('');
  const [validationError, setValidationError] = useState<string | null>(null);
  const [aiDraftNote, setAiDraftNote] = useState<string | null>(null);
  const [aiBusy, setAiBusy] = useState(false);

  useEffect(() => {
    if (editingEntry) {
      setSymptomName(editingEntry.symptom_name);
      setDescription(editingEntry.description ?? '');
      setSeverity(editingEntry.severity);
      setOccurredDate(toLocalDateInput(editingEntry.occurred_at));
      setOccurredTime(toLocalTimeInput(editingEntry.occurred_at, editingEntry.time_known));
      setEntryType(editingEntry.entry_type);
      setMedicationId(editingEntry.related_medication_id ?? '');
      setNotes(editingEntry.notes ?? '');
      setValidationError(null);
      setAiDraftNote(null);
    } else {
      setSymptomName('');
      setDescription('');
      setSeverity('mild');
      setOccurredDate(toLocalDateInput(new Date().toISOString()));
      setOccurredTime('');
      setEntryType('symptom');
      setMedicationId('');
      setNotes('');
      setValidationError(null);
      setAiDraftNote(null);
    }
  }, [editingEntry]);

  const instantNotice = evaluateInstantSafetyNotice(symptomName, description, severity);

  const handleOrganise = async () => {
    if (!onOrganiseNotes || !description.trim()) return;
    setAiBusy(true);
    setValidationError(null);
    try {
      const res = await onOrganiseNotes(description);
      const first = res.drafts[0];
      if (first) {
        setSymptomName(first.symptom_name);
        if (first.severity) setSeverity(first.severity);
        setAiDraftNote(
          'AI-organised, unconfirmed: please review these pre-filled fields carefully and press Save to record them.',
        );
      } else {
        setAiDraftNote('AI-organised, unconfirmed: no structured symptom fields were found in your text.');
      }
    } catch (err) {
      setValidationError(err instanceof Error ? err.message : 'Unable to organise notes right now.');
    } finally {
      setAiBusy(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setValidationError(null);

    const trimmedName = symptomName.trim();
    if (!trimmedName) {
      setValidationError('Please enter a symptom name.');
      return;
    }
    if (!occurredDate) {
      setValidationError('Please choose the date the symptom occurred.');
      return;
    }
    if (entryType === 'possible_side_effect' && !medicationId) {
      setValidationError('Please select a confirmed medication for a possible side effect.');
      return;
    }

    const { iso, timeKnown } = buildOccurredAtIso(occurredDate, occurredTime);
    const parsedTime = new Date(iso).getTime();
    if (Number.isNaN(parsedTime)) {
      setValidationError('Please provide a valid date and time.');
      return;
    }
    if (parsedTime > Date.now() + 5 * 60 * 1000) {
      setValidationError('Date and time cannot be more than 5 minutes in the future.');
      return;
    }

    const ok = await onSubmit({
      symptom_name: trimmedName,
      description: description.length > 0 ? description : null,
      severity,
      occurred_at: iso,
      time_known: timeKnown,
      entry_type: entryType,
      related_medication_id: medicationId || null,
      notes: notes.trim() ? notes.trim() : null,
    });

    if (ok && !editingEntry) {
      setSymptomName('');
      setDescription('');
      setSeverity('mild');
      setOccurredDate(toLocalDateInput(new Date().toISOString()));
      setOccurredTime('');
      setEntryType('symptom');
      setMedicationId('');
      setNotes('');
      setAiDraftNote(null);
    }
  };

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-semibold text-slate-900">
          {editingEntry ? 'Edit Symptom Entry' : 'Log a Symptom or Possible Side Effect'}
        </h2>
        {editingEntry && (
          <button
            type="button"
            onClick={onCancelEdit}
            className="rounded-md border border-slate-300 px-3 py-1 text-xs font-medium text-slate-800 hover:bg-slate-100"
          >
            Cancel editing
          </button>
        )}
      </div>

      {instantNotice.level !== 'none' && instantNotice.message && (
        <div
          role="alert"
          className="mt-3 rounded-md border border-amber-400 bg-amber-50 p-3 text-sm text-amber-950"
        >
          {instantNotice.message}
        </div>
      )}

      {aiDraftNote && (
        <div
          role="status"
          className="mt-3 rounded-md border border-sky-300 bg-sky-50 p-3 text-sm text-sky-950"
        >
          <strong>AI-organised, unconfirmed:</strong> {aiDraftNote}
        </div>
      )}

      {(validationError || errorMessage) && (
        <div
          role="alert"
          className="mt-3 rounded-md border border-rose-300 bg-rose-50 p-3 text-sm text-rose-900"
        >
          {validationError || errorMessage}
        </div>
      )}

      <form onSubmit={handleSubmit} className="mt-4 space-y-4">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="symptom-name-input" className="block text-sm font-medium text-slate-900">
              Symptom name <span className="text-rose-700">*</span>
            </label>
            <input
              id="symptom-name-input"
              type="text"
              required
              maxLength={100}
              value={symptomName}
              onChange={(e) => setSymptomName(e.target.value)}
              placeholder="e.g. Mild dizziness, Dry cough"
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-emerald-700 focus:outline-none focus:ring-2 focus:ring-emerald-600"
            />
          </div>

          <div>
            <label htmlFor="entry-type-select" className="block text-sm font-medium text-slate-900">
              Entry type
            </label>
            <select
              id="entry-type-select"
              value={entryType}
              onChange={(e) => setEntryType(e.target.value as EntryType)}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-emerald-700 focus:outline-none focus:ring-2 focus:ring-emerald-600"
            >
              <option value="symptom">Symptom</option>
              <option value="possible_side_effect">Possible side effect I noticed</option>
            </select>
          </div>
        </div>

        <SeveritySelector value={severity} onChange={setSeverity} disabled={submitting} />

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div>
            <label htmlFor="occurred-date-input" className="block text-sm font-medium text-slate-900">
              Date <span className="text-rose-700">*</span>
            </label>
            <input
              id="occurred-date-input"
              type="date"
              required
              max={todayStr}
              value={occurredDate}
              onChange={(e) => setOccurredDate(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-emerald-700 focus:outline-none focus:ring-2 focus:ring-emerald-600"
            />
          </div>

          <div>
            <label htmlFor="occurred-time-input" className="block text-sm font-medium text-slate-900">
              Time (optional)
            </label>
            <input
              id="occurred-time-input"
              type="time"
              value={occurredTime}
              onChange={(e) => setOccurredTime(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-emerald-700 focus:outline-none focus:ring-2 focus:ring-emerald-600"
            />
            <span className="mt-1 block text-xs text-slate-600">
              Leave blank if you only remember the date.
            </span>
          </div>

          <div>
            <label htmlFor="related-med-select" className="block text-sm font-medium text-slate-900">
              Related confirmed medicine{' '}
              {entryType === 'possible_side_effect' && <span className="text-rose-700">*</span>}
            </label>
            <select
              id="related-med-select"
              value={medicationId}
              onChange={(e) => setMedicationId(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-emerald-700 focus:outline-none focus:ring-2 focus:ring-emerald-600"
            >
              <option value="">None selected</option>
              {confirmedMedications.map((med) => (
                <option key={med.id} value={med.id}>
                  {med.name} ({med.event_date})
                </option>
              ))}
            </select>
            {confirmedMedications.length === 0 && (
              <span className="mt-1 block text-xs text-slate-600">
                No confirmed medicines available yet.
              </span>
            )}
          </div>
        </div>

        <div>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <label htmlFor="symptom-desc-input" className="block text-sm font-medium text-slate-900">
              Description (optional)
            </label>
            {showAiOrganise && onOrganiseNotes && (
              <button
                type="button"
                disabled={aiBusy || !description.trim()}
                onClick={handleOrganise}
                className="rounded border border-slate-300 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-800 hover:bg-slate-100 disabled:opacity-50"
              >
                {aiBusy ? 'Organising…' : 'Organise notes (AI draft)'}
              </button>
            )}
          </div>
          <textarea
            id="symptom-desc-input"
            rows={3}
            maxLength={2000}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Describe what you felt in your own words."
            className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-emerald-700 focus:outline-none focus:ring-2 focus:ring-emerald-600"
          />
        </div>

        <div>
          <label htmlFor="symptom-notes-input" className="block text-sm font-medium text-slate-900">
            Personal notes (optional)
          </label>
          <textarea
            id="symptom-notes-input"
            rows={2}
            maxLength={2000}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Triggers, rest, meals, or anything helpful to mention at your next visit."
            className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-emerald-700 focus:outline-none focus:ring-2 focus:ring-emerald-600"
          />
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <button
            type="submit"
            disabled={submitting}
            className="rounded-md bg-emerald-700 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-800 focus:outline-none focus:ring-2 focus:ring-emerald-600 focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {submitting
              ? 'Saving…'
              : editingEntry
                ? 'Save Changes'
                : 'Save Symptom Entry'}
          </button>
        </div>
      </form>
    </section>
  );
};
