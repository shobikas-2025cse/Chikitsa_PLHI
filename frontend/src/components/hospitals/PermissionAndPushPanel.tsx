import React from 'react';
import type { GeolocationPermissionState } from '../../services/locationProvider';
import type { LocationReminderSettings } from '../../types/hospitalLocations';

interface PermissionAndPushPanelProps {
  settings: LocationReminderSettings | null;
  geoPermission: GeolocationPermissionState;
  notificationPermission: NotificationPermission | 'unsupported';
  vapidConfigured: boolean;
  monitoringActive: boolean;
  geoError: string | null;
  busy: boolean;
  onEnableLocationReminders: () => void;
  onDisableLocationReminders: () => void;
  onEnablePush: () => void;
  onUpdatePreferences: (prefs: {
    cooldown_minutes: number;
    notify_on_arrival: boolean;
    notify_doctor_brief: boolean;
    notify_upcoming_appointment: boolean;
  }) => void;
}

export const PermissionAndPushPanel: React.FC<PermissionAndPushPanelProps> = ({
  settings,
  geoPermission,
  notificationPermission,
  vapidConfigured,
  monitoringActive,
  geoError,
  busy,
  onEnableLocationReminders,
  onDisableLocationReminders,
  onEnablePush,
  onUpdatePreferences,
}) => {
  const enabled = Boolean(settings?.location_reminders_enabled);

  return (
    <section className="space-y-4 rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
      <div>
        <h2 className="text-lg font-semibold text-slate-900">
          Location &amp; Notification Permissions
        </h2>
        <p className="mt-1 text-sm text-slate-700">
          Chikitsa uses your device location solely to check whether you have entered a hospital
          geofence you configured. Continuous movement history is never stored, and lock-screen
          notifications never display sensitive medical diagnoses or records.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <div className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs">
          <div className="text-slate-600">Location permission</div>
          <div className="mt-1 font-semibold uppercase text-slate-900">{geoPermission}</div>
          <div className="mt-0.5 text-slate-600">
            {monitoringActive ? 'Foreground proximity check active' : 'Not actively reading location'}
          </div>
        </div>

        <div className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs">
          <div className="text-slate-600">Browser notification permission</div>
          <div className="mt-1 font-semibold uppercase text-slate-900">{notificationPermission}</div>
          <div className="mt-0.5 text-slate-600">
            {settings?.has_active_push_subscription
              ? 'Web Push subscription registered'
              : 'Push subscription not active'}
          </div>
        </div>

        <div className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs">
          <div className="text-slate-600">Location reminders consent</div>
          <div className="mt-1 font-semibold uppercase text-slate-900">
            {enabled ? 'Enabled' : 'Disabled'}
          </div>
          <div className="mt-0.5 text-slate-600">
            {settings?.consent_revoked_at ? 'Consent revoked' : enabled ? 'Consent active' : 'Consent required'}
          </div>
        </div>
      </div>

      {geoPermission === 'denied' && (
        <div role="alert" className="rounded-md border border-rose-300 bg-rose-50 p-3 text-sm text-rose-900">
          Location permission is blocked in your browser settings. Enable location access for this
          site in your browser settings to use proximity reminders.
        </div>
      )}

      {geoError && (
        <div role="alert" className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950">
          {geoError}
        </div>
      )}

      <div className="flex flex-wrap gap-3">
        {!enabled ? (
          <button
            type="button"
            disabled={busy}
            onClick={onEnableLocationReminders}
            className="rounded-md bg-emerald-700 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-800 disabled:opacity-50"
          >
            Consent &amp; Enable Location Reminders
          </button>
        ) : (
          <button
            type="button"
            disabled={busy}
            onClick={onDisableLocationReminders}
            className="rounded-md border border-rose-300 bg-white px-4 py-2 text-sm font-medium text-rose-800 hover:bg-rose-50 disabled:opacity-50"
          >
            Disable &amp; Revoke Location Consent
          </button>
        )}

        <button
          type="button"
          disabled={busy}
          onClick={onEnablePush}
          className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {vapidConfigured
            ? 'Enable Browser Notifications (Web Push)'
            : 'Enable Browser Notifications (Foreground)'}
        </button>
      </div>

      {notificationPermission === 'denied' && (
        <div role="alert" className="rounded-md border border-rose-300 bg-rose-50 p-3 text-sm text-rose-900">
          Browser notification permission is denied. Enable notifications for this site in browser
          settings to receive system arrival alerts.
        </div>
      )}

      {settings && (
        <div className="space-y-2 border-t border-slate-100 pt-3 text-sm text-slate-800">
          <div className="font-medium text-slate-900">Notification Preferences</div>
          <div className="flex flex-wrap gap-4">
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={settings.notify_on_arrival}
                onChange={(e) =>
                  onUpdatePreferences({
                    cooldown_minutes: settings.cooldown_minutes,
                    notify_on_arrival: e.target.checked,
                    notify_doctor_brief: settings.notify_doctor_brief,
                    notify_upcoming_appointment: settings.notify_upcoming_appointment,
                  })
                }
              />
              <span>Hospital arrival reminder</span>
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={settings.notify_doctor_brief}
                onChange={(e) =>
                  onUpdatePreferences({
                    cooldown_minutes: settings.cooldown_minutes,
                    notify_on_arrival: settings.notify_on_arrival,
                    notify_doctor_brief: e.target.checked,
                    notify_upcoming_appointment: settings.notify_upcoming_appointment,
                  })
                }
              />
              <span>Mention approved AI Doctor Brief</span>
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={settings.notify_upcoming_appointment}
                onChange={(e) =>
                  onUpdatePreferences({
                    cooldown_minutes: settings.cooldown_minutes,
                    notify_on_arrival: settings.notify_on_arrival,
                    notify_doctor_brief: settings.notify_doctor_brief,
                    notify_upcoming_appointment: e.target.checked,
                  })
                }
              />
              <span>Upcoming appointment reminder</span>
            </label>
          </div>
        </div>
      )}

      <div className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700">
        <strong>Platform Note:</strong> Web Push can deliver notifications even when the tab is
        closed, <em>however</em> web browsers cannot reliably detect GPS geofence entry while
        completely closed. Keep Chikitsa open in the foreground/tab on laptop or mobile web, or use
        the future native Android/iOS app (Capacitor + OS geofencing) for closed-app background
        detection.
      </div>
    </section>
  );
};
