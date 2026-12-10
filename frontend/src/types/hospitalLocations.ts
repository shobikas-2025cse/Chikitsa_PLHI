export interface HospitalSearchResult {
  display_name: string;
  hospital_name: string;
  address: string;
  latitude: number;
  longitude: number;
}

export interface NearbyHospitalResult {
  hospital_name: string;
  address: string | null;
  latitude: number;
  longitude: number;
  distance_meters: number;
  facility_type: string;
  phone: string | null;
  website: string | null;
  emergency: string | null;
  opening_hours: string | null;
  directions_url: string;
  source: 'openstreetmap_overpass';
}

export interface NearbyHospitalSearchResponse {
  radius_meters: number;
  count: number;
  results: NearbyHospitalResult[];
}

export interface ResolvedPlace {
  display_name: string;
  latitude: number;
  longitude: number;
}

export interface PlaceHospitalSearchResponse {
  query: string;
  radius_meters: number;
  resolved_place: ResolvedPlace | null;
  count: number;
  results: NearbyHospitalResult[];
}

export interface HospitalLocation {
  id: string;
  hospital_name: string;
  address: string | null;
  latitude: number;
  longitude: number;
  radius_meters: number;
  linked_reminder_id: string | null;
  linked_reminder_title: string | null;
  linked_reminder_due_at?: string | null;
  enabled: boolean;
  inside_geofence: boolean;
  last_entered_at: string | null;
  last_exited_at: string | null;
  last_notified_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface HospitalLocationPayload {
  hospital_name: string;
  address: string | null;
  latitude: number;
  longitude: number;
  radius_meters: number;
  linked_reminder_id: string | null;
  enabled: boolean;
}

export interface LocationReminderSettings {
  location_reminders_enabled: boolean;
  consent_granted_at: string | null;
  consent_revoked_at: string | null;
  cooldown_minutes: number;
  notify_on_arrival: boolean;
  notify_doctor_brief: boolean;
  notify_upcoming_appointment: boolean;
  has_active_push_subscription: boolean;
}

export interface ReminderOption {
  id: string;
  title: string;
  due_at: string;
  status: string;
}

export interface GeofenceMatch {
  hospital_location_id: string;
  hospital_name: string;
  distance_meters: number;
  radius_meters: number;
  action: 'entered_notified' | 'entered_cooldown_skipped' | 'remained_inside' | 'exited' | 'outside';
  delivery_status: 'sent' | 'no_subscription' | 'skipped' | 'failed' | null;
  notification_title: string | null;
  notification_body: string | null;
}

export interface LocationPositionCheckResult {
  accepted: boolean;
  reason: string | null;
  matches: GeofenceMatch[];
}

export interface LocationNotificationEvent {
  id: string;
  hospital_location_id: string;
  hospital_name: string | null;
  event_type:
    | 'entered_notified'
    | 'entered_cooldown_skipped'
    | 'exited'
    | 'unreliable_reading_ignored';
  distance_meters: number;
  notification_title: string | null;
  notification_body: string | null;
  delivery_status: 'sent' | 'no_subscription' | 'skipped' | 'failed';
  created_at: string;
}
