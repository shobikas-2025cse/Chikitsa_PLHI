import React, { useCallback, useEffect, useRef, useState } from 'react';
import { HospitalForm } from '../components/hospitals/HospitalForm';
import { HospitalList } from '../components/hospitals/HospitalList';
import { NotificationHistoryList } from '../components/hospitals/NotificationHistoryList';
import { PermissionAndPushPanel } from '../components/hospitals/PermissionAndPushPanel';
import { ApiError } from '../services/api';
import { hospitalLocationsApi } from '../services/hospitalLocationsApi';
import {
  type GeolocationPermissionState,
  registerServiceWorkerAndSubscribePush,
  requestBrowserNotificationPermission,
  showLocalBrowserNotification,
  WebGeolocationProvider,
} from '../services/locationProvider';
import type {
  HospitalLocation,
  HospitalLocationPayload,
  LocationNotificationEvent,
  LocationReminderSettings,
  ReminderOption,
} from '../types/hospitalLocations';

const geoProvider = new WebGeolocationProvider();

export const HospitalLocationRemindersPage: React.FC = () => {
  const [hospitals, setHospitals] = useState<HospitalLocation[]>([]);
  const [reminders, setReminders] = useState<ReminderOption[]>([]);
  const [settings, setSettings] = useState<LocationReminderSettings | null>(null);
  const [events, setEvents] = useState<LocationNotificationEvent[]>([]);
  const [vapidInfo, setVapidInfo] = useState<{ configured: boolean; public_key: string }>({
    configured: false,
    public_key: '',
  });

  const [geoPermission, setGeoPermission] = useState<GeolocationPermissionState>('prompt');
  const [notifPermission, setNotifPermission] = useState<NotificationPermission | 'unsupported'>(
    typeof Notification !== 'undefined' ? Notification.permission : 'unsupported',
  );
  const [monitoringActive, setMonitoringActive] = useState(false);
  const [geoError, setGeoError] = useState<string | null>(null);

  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [pageError, setPageError] = useState<string | null>(null);
  const [statusBanner, setStatusBanner] = useState<string | null>(null);
  const [editingHospital, setEditingHospital] = useState<HospitalLocation | null>(null);
  const [sessionExpired, setSessionExpired] = useState(false);

  const lastCheckAtRef = useRef<number>(0);

  const handleApiError = useCallback((err: unknown, fallback: string): string => {
    if (err instanceof ApiError && err.status === 401) {
      setSessionExpired(true);
      return 'Your session has expired. Please sign in again.';
    }
    return err instanceof Error ? err.message : fallback;
  }, []);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setPageError(null);
    try {
      const [hList, remRes, setRes, evRes, vapidRes, perm] = await Promise.all([
        hospitalLocationsApi.listHospitals(),
        hospitalLocationsApi.listReminders(),
        hospitalLocationsApi.getSettings(),
        hospitalLocationsApi.listEvents(),
        hospitalLocationsApi.getVapidPublicKey(),
        geoProvider.getPermissionStatus(),
      ]);
      setHospitals(hList);
      setReminders(remRes.items);
      setSettings(setRes);
      setEvents(evRes.items);
      setVapidInfo(vapidRes);
      setGeoPermission(perm);
    } catch (err) {
      setPageError(handleApiError(err, 'Could not load Hospital Location Reminders.'));
    } finally {
      setLoading(false);
    }
  }, [handleApiError]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  useEffect(() => {
    if (!settings?.location_reminders_enabled || hospitals.every((h) => !h.enabled)) {
      setMonitoringActive(false);
      return;
    }

    setMonitoringActive(true);
    const stop = geoProvider.startMonitoring(
      async (reading) => {
        setGeoError(null);
        setGeoPermission('granted');
        const nowMs = Date.now();
        if (nowMs - lastCheckAtRef.current < 15000) return;
        lastCheckAtRef.current = nowMs;

        try {
          const result = await hospitalLocationsApi.checkPositionEntry(reading);
          if (!result.accepted && result.reason) {
            setGeoError(result.reason);
            return;
          }
          const notified = result.matches.find((m) => m.action === 'entered_notified');
          const cooldown = result.matches.find((m) => m.action === 'entered_cooldown_skipped');
          if (notified) {
            const msg = notified.notification_body || `Entered radius for ${notified.hospital_name}.`;
            setStatusBanner(msg);
            if (notified.delivery_status !== 'sent') {
              void showLocalBrowserNotification(
                notified.notification_title || `Chikitsa Reminder: Near ${notified.hospital_name}`,
                msg,
              );
            }
            void loadAll();
          } else if (cooldown) {
            setStatusBanner(
              `Near ${cooldown.hospital_name} — reminder already sent recently (cooldown active).`,
            );
          }
        } catch (err) {
          setGeoError(handleApiError(err, 'Unable to evaluate hospital proximity.'));
        }
      },
      (errMsg) => {
        setGeoError(errMsg);
        void geoProvider.getPermissionStatus().then(setGeoPermission);
      },
    );

    return () => {
      stop();
      setMonitoringActive(false);
    };
  }, [settings?.location_reminders_enabled, hospitals, handleApiError, loadAll]);

  const handleEnableLocation = async () => {
    setBusy(true);
    setPageError(null);
    try {
      const updated = await hospitalLocationsApi.enableLocationReminders();
      setSettings(updated);
      setStatusBanner('Location reminders enabled.');
    } catch (err) {
      setPageError(handleApiError(err, 'Could not enable location reminders.'));
    } finally {
      setBusy(false);
    }
  };

  const handleDisableLocation = async () => {
    setBusy(true);
    setPageError(null);
    try {
      const updated = await hospitalLocationsApi.disableLocationReminders();
      setSettings(updated);
      setStatusBanner('Location reminders disabled and consent revoked.');
    } catch (err) {
      setPageError(handleApiError(err, 'Could not disable location reminders.'));
    } finally {
      setBusy(false);
    }
  };

  const handleEnablePush = async () => {
    setBusy(true);
    setPageError(null);
    try {
      if (vapidInfo.configured && vapidInfo.public_key) {
        const sub = await registerServiceWorkerAndSubscribePush(vapidInfo.public_key);
        await hospitalLocationsApi.subscribePush({ ...sub, platform: 'web' });
        setStatusBanner('Browser Web Push notifications registered.');
      } else {
        const perm = await requestBrowserNotificationPermission();
        if (perm !== 'granted') {
          throw new Error(
            perm === 'unsupported'
              ? 'Browser Notification API is not supported in this browser.'
              : 'Browser notification permission was not granted.',
          );
        }
        setStatusBanner(
          'Browser notifications enabled for active foreground monitoring (configure VAPID keys for background Web Push).',
        );
      }
      setNotifPermission(typeof Notification !== 'undefined' ? Notification.permission : 'unsupported');
      const updated = await hospitalLocationsApi.getSettings();
      setSettings(updated);
    } catch (err) {
      setNotifPermission(typeof Notification !== 'undefined' ? Notification.permission : 'unsupported');
      setPageError(err instanceof Error ? err.message : 'Unable to register browser notifications.');
    } finally {
      setBusy(false);
    }
  };

  const handleUpdatePrefs = async (prefs: {
    cooldown_minutes: number;
    notify_on_arrival: boolean;
    notify_doctor_brief: boolean;
    notify_upcoming_appointment: boolean;
  }) => {
    try {
      const updated = await hospitalLocationsApi.updatePreferences(prefs);
      setSettings(updated);
    } catch (err) {
      setPageError(handleApiError(err, 'Unable to save notification preferences.'));
    }
  };

  const handleSaveHospital = async (payload: HospitalLocationPayload): Promise<boolean> => {
    setBusy(true);
    setFormError(null);
    try {
      if (editingHospital) {
        await hospitalLocationsApi.updateHospital(editingHospital.id, payload);
        setStatusBanner('Hospital location updated.');
        setEditingHospital(null);
      } else {
        await hospitalLocationsApi.createHospital(payload);
        setStatusBanner('Hospital location saved.');
      }
      await loadAll();
      return true;
    } catch (err) {
      setFormError(handleApiError(err, 'Could not save hospital location.'));
      return false;
    } finally {
      setBusy(false);
    }
  };

  const handleToggleHospital = async (hospital: HospitalLocation) => {
    try {
      await hospitalLocationsApi.updateHospital(hospital.id, {
        hospital_name: hospital.hospital_name,
        address: hospital.address,
        latitude: hospital.latitude,
        longitude: hospital.longitude,
        radius_meters: hospital.radius_meters,
        linked_reminder_id: hospital.linked_reminder_id,
        enabled: !hospital.enabled,
      });
      await loadAll();
    } catch (err) {
      setPageError(handleApiError(err, 'Could not update hospital status.'));
    }
  };

  const handleDeleteHospital = async (id: string) => {
    try {
      await hospitalLocationsApi.deleteHospital(id);
      if (editingHospital?.id === id) setEditingHospital(null);
      setStatusBanner('Hospital location deleted.');
      await loadAll();
    } catch (err) {
      setPageError(handleApiError(err, 'Could not delete hospital location.'));
    }
  };

  return (
    <div className="space-y-6">
      <header className="space-y-2">
        <h1 className="text-2xl font-bold text-slate-900">Hospital Location Reminders</h1>
        <p className="text-sm text-slate-700">
          Get a privacy-safe reminder to carry your medical records and AI Doctor Brief when your
          device enters a configured radius around a hospital.
        </p>
      </header>

      {sessionExpired && (
        <div role="alert" className="rounded-md border border-rose-300 bg-rose-50 p-3 text-sm text-rose-900">
          Your session has expired. Please sign in again.
        </div>
      )}

      {pageError && (
        <div role="alert" className="rounded-md border border-rose-300 bg-rose-50 p-3 text-sm text-rose-900">
          {pageError}
        </div>
      )}

      {statusBanner && (
        <div role="status" className="rounded-md border border-emerald-300 bg-emerald-50 p-3 text-sm text-emerald-950">
          {statusBanner}
        </div>
      )}

      {loading ? (
        <p role="status" className="rounded-md border border-slate-200 bg-white p-4 text-sm text-slate-700">
          Loading hospital reminder settings…
        </p>
      ) : (
        <>
          <PermissionAndPushPanel
            settings={settings}
            geoPermission={geoPermission}
            notificationPermission={notifPermission}
            vapidConfigured={vapidInfo.configured}
            monitoringActive={monitoringActive}
            geoError={geoError}
            busy={busy}
            onEnableLocationReminders={handleEnableLocation}
            onDisableLocationReminders={handleDisableLocation}
            onEnablePush={handleEnablePush}
            onUpdatePreferences={handleUpdatePrefs}
          />

          <HospitalForm
            reminders={reminders}
            editingHospital={editingHospital}
            geoProvider={geoProvider}
            submitting={busy}
            errorMessage={formError}
            onPermissionChange={setGeoPermission}
            onSubmit={handleSaveHospital}
            onCancelEdit={() => setEditingHospital(null)}
          />

          <HospitalList
            hospitals={hospitals}
            onEdit={setEditingHospital}
            onToggleEnabled={handleToggleHospital}
            onDelete={handleDeleteHospital}
          />

          <NotificationHistoryList events={events} />
        </>
      )}
    </div>
  );
};
