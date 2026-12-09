import React from 'react';
import type { ConfirmedMedicationOption, EntryType, SeverityLevel } from '../../types/symptoms';

export interface FilterValues {
  q: string;
  severity: SeverityLevel | '';
  entry_type: EntryType | '';
  medication_id: string;
  from: string;
  to: string;
}

interface SymptomFiltersProps {
  values: FilterValues;
  medications: ConfirmedMedicationOption[];
  onChange: (next: FilterValues) => void;
  onReset: () => void;
}

export const SymptomFilters: React.FC<SymptomFiltersProps> = ({
  values,
  medications,
  onChange,
  onReset,
}) => {
  return (
    <section aria-label="Filter symptom history" className="rounded-lg border border-slate-200 bg-white p-4">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-6">
        <div className="lg:col-span-2">
          <label htmlFor="filter-search-q" className="block text-xs font-medium text-slate-800">
            Search by symptom name
          </label>
          <input
            id="filter-search-q"
            type="search"
            value={values.q}
            onChange={(e) => onChange({ ...values, q: e.target.value })}
            placeholder="Search symptoms…"
            className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-900"
          />
        </div>

        <div>
          <label htmlFor="filter-severity" className="block text-xs font-medium text-slate-800">
            Severity
          </label>
          <select
            id="filter-severity"
            value={values.severity}
            onChange={(e) => onChange({ ...values, severity: e.target.value as SeverityLevel | '' })}
            className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900"
          >
            <option value="">All severities</option>
            <option value="mild">Mild</option>
            <option value="moderate">Moderate</option>
            <option value="severe">Severe</option>
          </select>
        </div>

        <div>
          <label htmlFor="filter-entry-type" className="block text-xs font-medium text-slate-800">
            Entry type
          </label>
          <select
            id="filter-entry-type"
            value={values.entry_type}
            onChange={(e) => onChange({ ...values, entry_type: e.target.value as EntryType | '' })}
            className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900"
          >
            <option value="">All types</option>
            <option value="symptom">Symptom</option>
            <option value="possible_side_effect">User-reported possible side effect</option>
          </select>
        </div>

        <div>
          <label htmlFor="filter-medication" className="block text-xs font-medium text-slate-800">
            Medicine
          </label>
          <select
            id="filter-medication"
            value={values.medication_id}
            onChange={(e) => onChange({ ...values, medication_id: e.target.value })}
            className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900"
          >
            <option value="">All medicines</option>
            {medications.map((m) => (
              <option key={m.id} value={m.id}>
                {m.name}
              </option>
            ))}
          </select>
        </div>

        <div className="flex items-end gap-2">
          <button
            type="button"
            onClick={onReset}
            className="w-full rounded-md border border-slate-300 bg-slate-50 px-3 py-1.5 text-sm font-medium text-slate-800 hover:bg-slate-100"
          >
            Reset filters
          </button>
        </div>
      </div>

      <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:w-1/2">
        <div>
          <label htmlFor="filter-from-date" className="block text-xs font-medium text-slate-800">
            From date
          </label>
          <input
            id="filter-from-date"
            type="date"
            value={values.from}
            onChange={(e) => onChange({ ...values, from: e.target.value })}
            className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm text-slate-900"
          />
        </div>
        <div>
          <label htmlFor="filter-to-date" className="block text-xs font-medium text-slate-800">
            To date
          </label>
          <input
            id="filter-to-date"
            type="date"
            value={values.to}
            onChange={(e) => onChange({ ...values, to: e.target.value })}
            className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 text-sm text-slate-900"
          />
        </div>
      </div>
    </section>
  );
};
