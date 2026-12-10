import React, { useState } from 'react';
import type { HospitalLocation } from '../../types/hospitalLocations';

interface HospitalListProps {
  hospitals: HospitalLocation[];
  onEdit: (hospital: HospitalLocation) => void;
  onToggleEnabled: (hospital: HospitalLocation) => Promise<void>;
  onDelete: (id: string) => Promise<void>;
}

export const HospitalList: React.FC<HospitalListProps> = ({
  hospitals,
  onEdit,
  onToggleEnabled,
  onDelete,
}) => {
  const [confirmId, setConfirmId] = useState<string | null>(null);

  return (
    <section className="space-y-3 rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="text-lg font-semibold text-slate-900">
        Saved Hospital Locations ({hospitals.length})
      </h2>

      {hospitals.length === 0 ? (
        <p className="text-sm text-slate-600">No hospitals saved yet.</p>
      ) : (
        <ul className="space-y-3">
          {hospitals.map((h) => (
            <li key={h.id} className="rounded-md border border-slate-200 p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="font-semibold text-slate-900">{h.hospital_name}</h3>
                    <span
                      className={`rounded-full px-2 py-0.5 text-xs font-medium ${
                        h.enabled
                          ? 'bg-emerald-50 text-emerald-900 ring-1 ring-emerald-300'
                          : 'bg-slate-100 text-slate-700'
                      }`}
                    >
                      {h.enabled ? 'Reminder Active' : 'Paused'}
                    </span>
                    {h.inside_geofence && (
                      <span className="rounded-full bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-950 ring-1 ring-amber-300">
                        Inside radius
                      </span>
                    )}
                  </div>
                  {h.address && <p className="text-xs text-slate-600">{h.address}</p>}
                  <p className="text-xs text-slate-700">
                    Coords: {h.latitude.toFixed(5)}, {h.longitude.toFixed(5)} | Radius:{' '}
                    {h.radius_meters >= 1000 ? `${h.radius_meters / 1000} km` : `${h.radius_meters} m`}
                  </p>
                  {h.linked_reminder_title && (
                    <p className="text-xs text-emerald-900">
                      Linked appointment: <strong>{h.linked_reminder_title}</strong>
                    </p>
                  )}
                </div>

                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => void onToggleEnabled(h)}
                    className="rounded border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-800 hover:bg-slate-100"
                  >
                    {h.enabled ? 'Disable' : 'Enable'}
                  </button>
                  <button
                    type="button"
                    onClick={() => onEdit(h)}
                    className="rounded border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-800 hover:bg-slate-100"
                  >
                    Edit
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirmId(h.id)}
                    className="rounded border border-rose-300 px-2.5 py-1 text-xs font-medium text-rose-800 hover:bg-rose-50"
                  >
                    Delete
                  </button>
                </div>
              </div>

              {confirmId === h.id && (
                <div role="dialog" aria-modal="true" className="mt-3 flex items-center gap-2 border-t border-slate-100 pt-2 text-xs">
                  <span>Delete {h.hospital_name}?</span>
                  <button
                    type="button"
                    onClick={async () => {
                      await onDelete(h.id);
                      setConfirmId(null);
                    }}
                    className="rounded bg-rose-700 px-2.5 py-1 font-medium text-white"
                  >
                    Confirm delete
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirmId(null)}
                    className="rounded border border-slate-300 px-2.5 py-1"
                  >
                    Cancel
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
};
