import { ArrowUpDown, RotateCcw, Search } from 'lucide-react';
import { Card } from '../../../components';
import type { RecordType, TimelineFiltersState } from '../types/health.types';
import { RECORD_TYPE_LABELS } from './recordDisplayUtils';

interface TimelineFiltersProps {
  filters: TimelineFiltersState;
  sortOrder: 'desc' | 'asc';
  onChangeFilters: (next: TimelineFiltersState) => void;
  onChangeSortOrder: (next: 'desc' | 'asc') => void;
  onReset: () => void;
}

const recordTypeOptions: Array<{ value: RecordType | 'all'; label: string }> = [
  { value: 'all', label: 'All record types' },
  { value: 'lab_report', label: RECORD_TYPE_LABELS.lab_report },
  { value: 'vital_check', label: RECORD_TYPE_LABELS.vital_check },
  { value: 'clinical_note', label: RECORD_TYPE_LABELS.clinical_note },
  { value: 'imaging_summary', label: RECORD_TYPE_LABELS.imaging_summary },
  { value: 'medication_review', label: RECORD_TYPE_LABELS.medication_review },
];

export function TimelineFilters({
  filters,
  sortOrder,
  onChangeFilters,
  onChangeSortOrder,
  onReset,
}: TimelineFiltersProps) {
  const hasActiveFilters =
    filters.search.trim() !== '' ||
    filters.recordType !== 'all' ||
    filters.startDate !== '' ||
    filters.endDate !== '' ||
    filters.onlyVerified;

  return (
    <Card>
      <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-5">
        {/* Search */}
        <div className="lg:col-span-2">
          <label
            htmlFor="timeline-search"
            className="mb-1 block text-xs font-medium text-slate-600"
          >
            Search records or documents
          </label>
          <div className="relative">
            <Search
              className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400"
              aria-hidden="true"
            />
            <input
              id="timeline-search"
              type="search"
              value={filters.search}
              onChange={(e) =>
                onChangeFilters({ ...filters, search: e.target.value })
              }
              placeholder="Search test, document name, or metric..."
              className="w-full rounded-lg border border-slate-300 bg-white py-2 pr-3 pl-9 text-sm text-slate-900 placeholder:text-slate-400 focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-500/20"
            />
          </div>
        </div>

        {/* Record Type */}
        <div>
          <label
            htmlFor="timeline-record-type"
            className="mb-1 block text-xs font-medium text-slate-600"
          >
            Record type
          </label>
          <select
            id="timeline-record-type"
            value={filters.recordType}
            onChange={(e) =>
              onChangeFilters({
                ...filters,
                recordType: e.target.value as RecordType | 'all',
              })
            }
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-500/20"
          >
            {recordTypeOptions.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>

        {/* Start Date */}
        <div>
          <label
            htmlFor="timeline-start-date"
            className="mb-1 block text-xs font-medium text-slate-600"
          >
            From date
          </label>
          <input
            id="timeline-start-date"
            type="date"
            value={filters.startDate}
            onChange={(e) =>
              onChangeFilters({ ...filters, startDate: e.target.value })
            }
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-500/20"
          />
        </div>

        {/* End Date */}
        <div>
          <label
            htmlFor="timeline-end-date"
            className="mb-1 block text-xs font-medium text-slate-600"
          >
            To date
          </label>
          <input
            id="timeline-end-date"
            type="date"
            value={filters.endDate}
            onChange={(e) =>
              onChangeFilters({ ...filters, endDate: e.target.value })
            }
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-500/20"
          />
        </div>
      </div>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-3">
        <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-slate-700">
          <input
            type="checkbox"
            checked={filters.onlyVerified}
            onChange={(e) =>
              onChangeFilters({ ...filters, onlyVerified: e.target.checked })
            }
            className="h-4 w-4 rounded border-slate-300 text-teal-600 focus:ring-teal-500"
          />
          Show confirmed (verified) records only
        </label>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() =>
              onChangeSortOrder(sortOrder === 'desc' ? 'asc' : 'desc')
            }
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <ArrowUpDown className="h-3.5 w-3.5 text-slate-500" aria-hidden="true" />
            {sortOrder === 'desc' ? 'Newest first' : 'Oldest first'}
          </button>

          {hasActiveFilters ? (
            <button
              type="button"
              onClick={onReset}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
            >
              <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
              Reset
            </button>
          ) : null}
        </div>
      </div>
    </Card>
  );
}
