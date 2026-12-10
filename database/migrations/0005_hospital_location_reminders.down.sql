-- Rollback 0005: Drop Location-Based Hospital Reminders tables, policies, and triggers
DROP POLICY IF EXISTS location_events_owner_all ON public.location_notification_events;
DROP POLICY IF EXISTS push_subscriptions_owner_all ON public.push_subscriptions;
DROP POLICY IF EXISTS location_settings_owner_all ON public.location_reminder_settings;
DROP POLICY IF EXISTS hospital_locations_owner_all ON public.hospital_locations;

DROP TRIGGER IF EXISTS trg_hospital_locations_reminder_owner ON public.hospital_locations;
DROP FUNCTION IF EXISTS public.enforce_hospital_reminder_owner();

DROP TABLE IF EXISTS public.location_notification_events;
DROP TABLE IF EXISTS public.push_subscriptions;
DROP TABLE IF EXISTS public.location_reminder_settings;
DROP TABLE IF EXISTS public.hospital_locations;
