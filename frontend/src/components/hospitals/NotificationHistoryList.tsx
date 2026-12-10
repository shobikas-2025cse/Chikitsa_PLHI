import React from 'react';
import type { LocationNotificationEvent } from '../../types/hospitalLocations';

interface NotificationHistoryListProps {
  events: LocationNotificationEvent[];
}

export const NotificationHistoryList: React.FC<NotificationHistoryListProps> = ({ events }) => {
  return (
    <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="text-lg font-semibold text-slate-900">
        Proximity &amp; Notification History ({events.length})
      </h2>
      {events.length === 0 ? (
        <p className="mt-2 text-sm text-slate-600">No proximity events recorded yet.</p>
      ) : (
        <ul className="mt-3 space-y-2 text-sm">
          {events.map((ev) => (
            <li key={ev.id} className="rounded border border-slate-200 bg-slate-50 p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <strong>{ev.hospital_name ?? 'Hospital'}</strong>
                <span className="text-xs text-slate-600">
                  {new Date(ev.created_at).toLocaleString('en-IN')} | {ev.event_type} ({ev.delivery_status}) |{' '}
                  {ev.distance_meters} m
                </span>
              </div>
              {ev.notification_body && (
                <p className="mt-1 text-xs text-slate-800">{ev.notification_body}</p>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
};
