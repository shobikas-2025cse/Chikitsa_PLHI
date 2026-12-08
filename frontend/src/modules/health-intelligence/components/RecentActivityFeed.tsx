import { Clock3, FileText } from 'lucide-react';
import { Card, EmptyState, StatusBadge } from '../../../components';
import type { HealthActivityItem } from '../types/health.types';
import { formatDateTime } from './recordDisplayUtils';

interface RecentActivityFeedProps {
  items: HealthActivityItem[];
}

export function RecentActivityFeed({ items }: RecentActivityFeedProps) {
  return (
    <Card>
      <div className="mb-4">
        <h2 className="text-base font-semibold text-slate-900">
          Recent Health Activity
        </h2>
        <p className="text-xs text-slate-500">
          Chronological audit log of record confirmations and document ingestion.
        </p>
      </div>

      {items.length === 0 ? (
        <EmptyState
          title="No recent activity"
          description="Activity updates will appear as health documents are processed and confirmed."
        />
      ) : (
        <ul className="space-y-3">
          {items.map((item) => (
            <li
              key={item.id}
              className="flex flex-col gap-2 rounded-lg border border-slate-100 bg-slate-50/70 p-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-sm font-medium text-slate-800">
                  {item.action}
                </span>
                <StatusBadge
                  status={item.verificationStatus}
                  isDemo={item.isDemoData}
                />
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
                <span className="inline-flex items-center gap-1 truncate">
                  <FileText className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
                  <span className="truncate">{item.sourceDocumentName}</span>
                </span>
                <span className="inline-flex items-center gap-1">
                  <Clock3 className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
                  {formatDateTime(item.timestamp)}
                </span>
              </div>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
