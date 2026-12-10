import { requestJson } from './api';
import type {
  HospitalLocation,
  HospitalLocationPayload,
  HospitalSearchResult,
  LocationNotificationEvent,
  LocationPositionCheckResult,
  LocationReminderSettings,
  NearbyHospitalSearchResponse,
  PlaceHospitalSearchResponse,
  ReminderOption,
} from '../types/hospitalLocations';

export const hospitalLocationsApi = {
  searchHospitals(query: string) {
    return requestJson<HospitalSearchResult[]>(
      `/api/hospital-locations/search?q=${encodeURIComponent(query)}`,
    );
  },
  searchHospitalsByPlace(query: string, radiusMeters = 5000) {
    return requestJson<PlaceHospitalSearchResponse>(
      `/api/hospital-locations/search-by-place?q=${encodeURIComponent(query)}&radius_meters=${encodeURIComponent(String(radiusMeters))}`,
    );
  },
  searchNearbyHospitals(lat: number, lon: number, radiusMeters = 5000) {
    return requestJson<NearbyHospitalSearchResponse>(
      `/api/hospital-locations/nearby?lat=${encodeURIComponent(String(lat))}&lon=${encodeURIComponent(String(lon))}&radius_meters=${encodeURIComponent(String(radiusMeters))}`,
    );
  },
  listHospitals() {
    return requestJson<HospitalLocation[]>('/api/hospital-locations');
  },
  createHospital(payload: HospitalLocationPayload) {
    return requestJson<HospitalLocation>('/api/hospital-locations', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },
  updateHospital(id: string, payload: HospitalLocationPayload) {
    return requestJson<HospitalLocation>(`/api/hospital-locations/${id}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  },
  deleteHospital(id: string) {
    return requestJson<{ deleted: boolean }>(`/api/hospital-locations/${id}`, {
      method: 'DELETE',
    });
  },
  listReminders() {
    return requestJson<{ items: ReminderOption[]; total: number }>('/api/v1/reminders?limit=50');
  },
  getSettings() {
    return requestJson<LocationReminderSettings>('/api/location-reminders/settings');
  },
  enableLocationReminders() {
    return requestJson<LocationReminderSettings>('/api/location-reminders/enable', {
      method: 'POST',
    });
  },
  disableLocationReminders() {
    return requestJson<LocationReminderSettings>('/api/location-reminders/disable', {
      method: 'POST',
    });
  },
  updatePreferences(prefs: {
    cooldown_minutes: number;
    notify_on_arrival: boolean;
    notify_doctor_brief: boolean;
    notify_upcoming_appointment: boolean;
  }) {
    return requestJson<LocationReminderSettings>('/api/location-reminders/preferences', {
      method: 'PUT',
      body: JSON.stringify(prefs),
    });
  },
  getVapidPublicKey() {
    return requestJson<{ configured: boolean; public_key: string }>('/api/notifications/vapid-public-key');
  },
  subscribePush(sub: { endpoint: string; keys: { p256dh: string; auth: string }; platform?: 'web' | 'android' | 'ios' }) {
    return requestJson<{ id: string; active: boolean }>('/api/notifications/subscribe', {
      method: 'POST',
      body: JSON.stringify(sub),
    });
  },
  unsubscribePush(endpoint: string) {
    return requestJson<{ unsubscribed: boolean }>('/api/notifications/subscribe', {
      method: 'DELETE',
      body: JSON.stringify({ endpoint }),
    });
  },
  checkPositionEntry(pos: {
    latitude: number;
    longitude: number;
    accuracy_meters: number;
    recorded_at: string;
  }) {
    return requestJson<LocationPositionCheckResult>('/api/location-events/entry', {
      method: 'POST',
      body: JSON.stringify(pos),
    });
  },
  listEvents() {
    return requestJson<{ items: LocationNotificationEvent[]; total: number }>('/api/location-events?limit=25');
  },
};
