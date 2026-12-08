import { Building2, Calendar, FileText, ShieldCheck } from 'lucide-react';
import { Card, EmptyState, StatusBadge } from '../../../components';
import type { HealthRecord } from '../types/health.types';
import {
  formatDateTime,
  formatRecordDate,
  RECORD_TYPE_LABELS,
} from './recordDisplayUtils';

interface RecordDetailPanelProps {
  record: HealthRecord | null;
}

export function RecordDetailPanel({ record }: RecordDetailPanelProps) {
  if (!record) {
    return (
      <Card>
        <EmptyState
          title="Select a record to inspect"
          description="Click any entry in the chronological timeline to inspect its source document, verification details, and recorded measurements."
        />
      </Card>
    );
  }

  return (
    <Card className="sticky top-6 space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-100 pb-4">
        <div>
          <span className="inline-block rounded-md bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700">
            {RECORD_TYPE_LABELS[record.recordType]}
          </span>
          <h2 className="mt-2 text-base font-semibold text-slate-900">
            {record.title}
          </h2>
        </div>
        <StatusBadge
          status={record.verificationStatus}
          isDemo={record.isDemoData}
        />
      </div>

      <dl className="space-y-2.5 text-xs">
        <div className="flex items-start gap-2 text-slate-600">
          <Calendar className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" aria-hidden="true" />
          <div>
            <dt className="font-medium text-slate-500">Record Date</dt>
            <dd className="text-slate-900">
              {formatRecordDate(record.recordDate)}
            </dd>
          </div>
        </div>

        <div className="flex items-start gap-2 text-slate-600">
          <FileText className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" aria-hidden="true" />
          <div className="min-w-0">
            <dt className="font-medium text-slate-500">Source Document</dt>
            <dd className="break-all text-slate-900">
              {record.sourceDocumentName}
            </dd>
          </div>
        </div>

        {record.providerOrLab ? (
          <div className="flex items-start gap-2 text-slate-600">
            <Building2 className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" aria-hidden="true" />
            <div>
              <dt className="font-medium text-slate-500">Source Facility</dt>
              <dd className="text-slate-900">{record.providerOrLab}</dd>
            </div>
          </div>
        ) : null}

        {record.verifiedAt ? (
          <div className="flex items-start gap-2 text-slate-600">
            <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" aria-hidden="true" />
            <div>
              <dt className="font-medium text-slate-500">Verified Timestamp</dt>
              <dd className="text-slate-900">
                {formatDateTime(record.verifiedAt)}
              </dd>
            </div>
          </div>
        ) : null}
      </dl>

      <div className="rounded-lg border border-slate-100 bg-slate-50 p-3 text-xs leading-relaxed text-slate-700">
        {record.summary}
      </div>

      {record.verificationStatus !== 'verified' ? (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
          This record has not yet been confirmed by the verification module and
          is excluded from verified summaries and trend charts.
        </div>
      ) : null}

      <div>
        <h3 className="mb-2 text-xs font-semibold tracking-wide text-slate-500 uppercase">
          Recorded Measurements
        </h3>
        {record.measurements.length === 0 ? (
          <p className="text-xs text-slate-500">
            No structured numerical measurements attached to this record.
          </p>
        ) : (
          <div className="overflow-hidden rounded-lg border border-slate-200">
            <table className="min-w-full divide-y divide-slate-200 text-xs">
              <thead className="bg-slate-50 text-left font-semibold text-slate-600">
                <tr>
                  <th className="px-3 py-2">Metric</th>
                  <th className="px-3 py-2">Value</th>
                  <th className="px-3 py-2">Document Ref.</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 bg-white">
                {record.measurements.map((m) => (
                  <tr key={m.id}>
                    <td className="px-3 py-2 font-medium text-slate-800">
                      {m.label}
                    </td>
                    <td className="px-3 py-2 text-slate-900">
                      {m.value} {m.unit}
                    </td>
                    <td className="px-3 py-2 text-slate-500">
                      {m.referenceRange ?? '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {record.notes ? (
        <p className="text-xs text-slate-500">Note: {record.notes}</p>
      ) : null}
    </Card>
  );
}
