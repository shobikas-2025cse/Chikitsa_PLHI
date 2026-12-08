import { Link } from 'react-router-dom';
import { ArrowRight, Calendar, FileCheck2 } from 'lucide-react';
import { Card, EmptyState, StatusBadge } from '../../../components';
import type { HealthRecord } from '../types/health.types';
import { formatRecordDate, RECORD_TYPE_LABELS } from './recordDisplayUtils';

interface LatestReportsListProps {
  records: HealthRecord[];
  maxItems?: number;
}

export function LatestReportsList({
  records,
  maxItems = 4,
}: LatestReportsListProps) {
  const confirmedOnly = records
    .filter((record) => record.verificationStatus === 'verified')
    .slice(0, maxItems);

  return (
    <Card>
      <div className="mb-4 flex items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-slate-900">
            Latest Confirmed Health Reports
          </h2>
          <p className="text-xs text-slate-500">
            Only records confirmed by the verification module are shown here.
          </p>
        </div>
        <Link
          to="/health/timeline"
          className="inline-flex items-center gap-1 text-xs font-medium text-teal-700 hover:text-teal-800"
        >
          View timeline
          <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
        </Link>
      </div>

      {confirmedOnly.length === 0 ? (
        <EmptyState
          title="No confirmed reports available"
          description="Confirmed health reports will appear here after passing verification."
        />
      ) : (
        <ul className="divide-y divide-slate-100">
          {confirmedOnly.map((record) => (
            <li key={record.id} className="py-3.5 first:pt-0 last:pb-0">
              <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                <div className="min-w-0 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-medium text-slate-900">
                      {record.title}
                    </span>
                    <span className="rounded-md bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600">
                      {RECORD_TYPE_LABELS[record.recordType]}
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-500">
                    <span className="inline-flex items-center gap-1">
                      <Calendar className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
                      {formatRecordDate(record.recordDate)}
                    </span>
                    <span className="inline-flex items-center gap-1 truncate">
                      <FileCheck2 className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
                      <span className="truncate">{record.sourceDocumentName}</span>
                    </span>
                  </div>
                </div>
                <div className="shrink-0">
                  <StatusBadge
                    status={record.verificationStatus}
                    isDemo={record.isDemoData}
                  />
                </div>
              </div>
              {record.measurements.length > 0 ? (
                <div className="mt-2.5 flex flex-wrap gap-2">
                  {record.measurements.slice(0, 4).map((m) => (
                    <span
                      key={m.id}
                      className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-slate-50 px-2 py-1 text-xs text-slate-700"
                    >
                      <span className="font-medium">{m.label}:</span>
                      <span>
                        {m.value} {m.unit}
                      </span>
                    </span>
                  ))}
                </div>
              ) : null}
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
