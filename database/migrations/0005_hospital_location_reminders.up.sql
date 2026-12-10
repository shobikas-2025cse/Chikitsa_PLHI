-- Migration 0005: Location-Based Hospital Reminders (Geofencing & Web Push)
-- Privacy-by-design: stores ONLY hospital coordinates and user consent/settings;
-- NEVER stores continuous user GPS movement history.

CREATE TABLE IF NOT EXISTS public.hospital_locations (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    hospital_name text NOT NULL CHECK (
        char_length(btrim(hospital_name)) BETWEEN 1 AND 160
        AND hospital_name = btrim(hospital_name)
    ),
    address text CHECK (address IS NULL OR char_length(address) <= 500),
    latitude double precision NOT NULL CHECK (latitude BETWEEN -90.0 AND 90.0),
    longitude double precision NOT NULL CHECK (longitude BETWEEN -180.0 AND 180.0),
    radius_meters integer NOT NULL DEFAULT 500 CHECK (radius_meters BETWEEN 100 AND 10000),
    linked_reminder_id uuid REFERENCES public.reminders(id) ON DELETE SET NULL,
    enabled boolean NOT NULL DEFAULT true,
    inside_geofence boolean NOT NULL DEFAULT false,
    last_entered_at timestamptz,
    last_exited_at timestamptz,
    last_notified_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_hospital_locations_user_enabled
    ON public.hospital_locations(user_id, enabled, created_at DESC);

CREATE TABLE IF NOT EXISTS public.location_reminder_settings (
    user_id uuid PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    location_reminders_enabled boolean NOT NULL DEFAULT false,
    consent_granted_at timestamptz,
    consent_revoked_at timestamptz,
    cooldown_minutes integer NOT NULL DEFAULT 180 CHECK (cooldown_minutes BETWEEN 15 AND 1440),
    notify_on_arrival boolean NOT NULL DEFAULT true,
    notify_doctor_brief boolean NOT NULL DEFAULT true,
    notify_upcoming_appointment boolean NOT NULL DEFAULT true,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.push_subscriptions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    endpoint text NOT NULL UNIQUE,
    p256dh text NOT NULL,
    auth_secret text NOT NULL,
    user_agent text,
    platform text NOT NULL DEFAULT 'web' CHECK (platform IN ('web', 'android', 'ios')),
    active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_push_subscriptions_user_active
    ON public.push_subscriptions(user_id, active);

CREATE TABLE IF NOT EXISTS public.location_notification_events (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    hospital_location_id uuid NOT NULL REFERENCES public.hospital_locations(id) ON DELETE CASCADE,
    event_type text NOT NULL CHECK (
        event_type IN (
            'entered_notified',
            'entered_cooldown_skipped',
            'exited',
            'unreliable_reading_ignored'
        )
    ),
    distance_meters integer NOT NULL CHECK (distance_meters >= 0),
    notification_title text,
    notification_body text,
    delivery_status text NOT NULL CHECK (
        delivery_status IN ('sent', 'no_subscription', 'skipped', 'failed')
    ),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_location_events_user_created
    ON public.location_notification_events(user_id, created_at DESC);

-- Guarantee linked_reminder_id belongs to the same user
CREATE OR REPLACE FUNCTION public.enforce_hospital_reminder_owner()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_ok boolean;
BEGIN
    IF NEW.linked_reminder_id IS NOT NULL THEN
        SELECT EXISTS (
            SELECT 1 FROM public.reminders r
            WHERE r.id = NEW.linked_reminder_id AND r.owner_user_id = NEW.user_id
        ) INTO v_ok;

        IF v_ok IS DISTINCT FROM true THEN
            RAISE EXCEPTION 'linked_reminder_id must belong to the authenticated user';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_hospital_locations_reminder_owner ON public.hospital_locations;
CREATE TRIGGER trg_hospital_locations_reminder_owner
BEFORE INSERT OR UPDATE ON public.hospital_locations
FOR EACH ROW EXECUTE FUNCTION public.enforce_hospital_reminder_owner();

-- Enforce strict RLS on all 4 tables
ALTER TABLE public.hospital_locations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.hospital_locations FORCE ROW LEVEL SECURITY;
ALTER TABLE public.location_reminder_settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.location_reminder_settings FORCE ROW LEVEL SECURITY;
ALTER TABLE public.push_subscriptions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.push_subscriptions FORCE ROW LEVEL SECURITY;
ALTER TABLE public.location_notification_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.location_notification_events FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS hospital_locations_owner_all ON public.hospital_locations;
CREATE POLICY hospital_locations_owner_all ON public.hospital_locations
    FOR ALL TO authenticated
    USING (auth.uid() = user_id)
    WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS location_settings_owner_all ON public.location_reminder_settings;
CREATE POLICY location_settings_owner_all ON public.location_reminder_settings
    FOR ALL TO authenticated
    USING (auth.uid() = user_id)
    WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS push_subscriptions_owner_all ON public.push_subscriptions;
CREATE POLICY push_subscriptions_owner_all ON public.push_subscriptions
    FOR ALL TO authenticated
    USING (auth.uid() = user_id)
    WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS location_events_owner_all ON public.location_notification_events;
CREATE POLICY location_events_owner_all ON public.location_notification_events
    FOR ALL TO authenticated
    USING (auth.uid() = user_id)
    WITH CHECK (auth.uid() = user_id);
