import { FileText } from 'lucide-react';
import { Card } from '../../../components';
import { formatRecordDate } from './recordDisplayUtils';

interface MetricCardProps {
  label: string;
  value: string | number;
  unit?: string;
  recordedDate?: string;
  sourceDocumentName?: string;
  sublabel?: string;
  isDemoData?: boolean;
}

export function MetricCard({
  label,
  value,
  unit,
  recordedDate,
  sourceDocumentName,
  sublabel,
  isDemoData = false,
}: MetricCardProps) {
  return (
    <Card className="flex flex-col justify-between transition-colors hover:border-teal-200">
      <div>
        <div className="flex items-start justify-between gap-2">
          <p className="text-xs font-medium tracking-wide text-slate-500 uppercase">
            {label}
          </p>
          {isDemoData ? (
            <span className="rounded bg-sky-50 px-1.5 py-0.5 text-[10px] font-semibold text-sky-700">
              DEMO
            </span>
          ) : null}
        </div>
        <div className="mt-2 flex items-baseline gap-1.5">
          <span className="text-2xl font-semibold tracking-tight text-slate-900">
            {value}
          </span>
          {unit ? (
            <span className="text-sm font-medium text-slate-500">{unit}</span>
          ) : null}
        </div>
        {sublabel ? (
          <p className="mt-1 text-xs text-slate-500">{sublabel}</p>
        ) : null}
      </div>

      {recordedDate || sourceDocumentName ? (
        <div className="mt-3 border-t border-slate-100 pt-2.5 text-xs text-slate-500">
          {recordedDate ? <div>Recorded {formatRecordDate(recordedDate)}</div> : null}
          {sourceDocumentName ? (
            <div className="mt-0.5 flex items-center gap-1 truncate text-slate-400">
              <FileText className="h-3 w-3 shrink-0" aria-hidden="true" />
              <span className="truncate" title={sourceDocumentName}>
                {sourceDocumentName}
              </span>
            </div>
          ) : null}
        </div>
      ) : null}
    </Card>
  );
}
