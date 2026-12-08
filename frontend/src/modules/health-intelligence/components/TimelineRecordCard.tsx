import { Calendar, ChevronRight, FileText } from 'lucide-react';
import { StatusBadge } from '../../../components';
import type { HealthRecord } from '../types/health.types';
import { formatRecordDate, RECORD_TYPE_LABELS } from './recordDisplayUtils';

interface TimelineRecordCardProps {
  record: HealthRecord;
  isSelected: boolean;
  onSelect: (recordId: string) => void;
}

export function TimelineRecordCard({
  record,
  isSelected,
  onSelect,
}: TimelineRecordCardProps) {
  return (
    <div className="relative pl-7">
      {/* Timeline rail & node */}
      <span
        className={`absolute top-5 left-2.5 h-3 w-3 -translate-x-1/2 rounded-full border-2 ${
          isSelected
            ? 'border-teal-600 bg-teal-600'
            : record.verificationStatus === 'verified'
              ? 'border-teal-600 bg-white'
              : 'border-amber-500 bg-white'
        }`}
        aria-hidden="true"
      />

      <button
        type="button"
        onClick={() => onSelect(record.id)}
        aria-pressed={isSelected}
        className={`w-full rounded-xl border p-4 text-left transition-colors focus:outline-none focus:ring-2 focus:ring-teal-500/30 ${
          isSelected
            ? 'border-teal-500 bg-teal-50/30 shadow-xs'
            : 'border-slate-200 bg-white hover:border-slate-300 hover:bg-slate-50/60'
        }`}
      >
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1 text-xs font-semibold text-teal-700">
                <Calendar className="h-3.5 w-3.5" aria-hidden="true" />
                {formatRecordDate(record.recordDate)}
              </span>
              <span className="rounded-md bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">
                {RECORD_TYPE_LABELS[record.recordType]}
              </span>
            </div>
            <h3 className="text-sm font-semibold text-slate-900">
              {record.title}
            </h3>
          </div>

          <div className="flex items-center gap-2">
            <StatusBadge
              status={record.verificationStatus}
              isDemo={record.isDemoData}
            />
            <ChevronRight
              className={`h-4 w-4 shrink-0 ${
                isSelected ? 'text-teal-600' : 'text-slate-400'
              }`}
              aria-hidden="true"
            />
          </div>
        </div>

        <p className="mt-2 line-clamp-2 text-xs leading-relaxed text-slate-600">
          {record.summary}
        </p>

        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-2.5 text-xs text-slate-500">
          <span className="inline-flex items-center gap-1.5 truncate">
            <FileText className="h-3.5 w-3.5 shrink-0 text-slate-400" aria-hidden="true" />
            <span className="truncate">{record.sourceDocumentName}</span>
          </span>
          <span>
            {record.measurements.length > 0
              ? `${record.measurements.length} measurements`
              : 'Summary only'}
          </span>
        </div>
      </button>
    </div>
  );
}
