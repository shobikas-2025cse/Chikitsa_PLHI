-- Migration 0003: Symptom & Side-effect Tracking module
-- Adds public.symptom_logs, indexes, triggers, strict RLS policies, and SQL aggregation RPCs.
-- Linked confirmed medications reference public.timeline_events(id) where event_type = 'medication' and is_verified = true.
-- Linked family profiles reference public.family_members(id).

CREATE TABLE IF NOT EXISTS public.symptom_logs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    profile_id uuid REFERENCES public.family_members(id) ON DELETE SET NULL,
    symptom_name text NOT NULL CHECK (
        char_length(btrim(symptom_name)) BETWEEN 1 AND 100
        AND symptom_name = btrim(symptom_name)
    ),
    description text CHECK (description IS NULL OR char_length(description) <= 2000),
    severity text NOT NULL CHECK (severity IN ('mild', 'moderate', 'severe')),
    occurred_at timestamptz NOT NULL CHECK (
        occurred_at >= '1900-01-01T00:00:00Z'::timestamptz
        AND occurred_at <= now() + interval '5 minutes'
    ),
    time_known boolean NOT NULL DEFAULT true,
    entry_type text NOT NULL DEFAULT 'symptom' CHECK (entry_type IN ('symptom', 'possible_side_effect')),
    related_medication_id uuid REFERENCES public.timeline_events(id) ON DELETE SET NULL,
    related_medication_name text CHECK (
        related_medication_name IS NULL OR char_length(related_medication_name) <= 200
    ),
    notes text CHECK (notes IS NULL OR char_length(notes) <= 2000),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

-- Required indexes
CREATE INDEX IF NOT EXISTS idx_symptom_logs_user_occurred
    ON public.symptom_logs(user_id, occurred_at DESC, id DESC);
CREATE INDEX IF NOT EXISTS idx_symptom_logs_user_severity
    ON public.symptom_logs(user_id, severity);
CREATE INDEX IF NOT EXISTS idx_symptom_logs_user_medication
    ON public.symptom_logs(user_id, related_medication_id);
CREATE INDEX IF NOT EXISTS idx_symptom_logs_user_symptom_lower
    ON public.symptom_logs(user_id, lower(symptom_name));

-- Maintain updated_at automatically
CREATE OR REPLACE FUNCTION public.set_symptom_logs_updated_at()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_symptom_logs_updated_at ON public.symptom_logs;
CREATE TRIGGER trg_symptom_logs_updated_at
BEFORE UPDATE ON public.symptom_logs
FOR EACH ROW EXECUTE FUNCTION public.set_symptom_logs_updated_at();

-- Strongest DB-level guarantee for medication & profile ownership + medication confirmation
CREATE OR REPLACE FUNCTION public.enforce_symptom_links_owner_and_confirmed()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_med_ok boolean;
    v_profile_ok boolean;
BEGIN
    IF NEW.entry_type = 'possible_side_effect' AND NEW.related_medication_id IS NULL THEN
        IF TG_OP = 'INSERT'
           OR NEW.entry_type IS DISTINCT FROM OLD.entry_type
           OR NEW.related_medication_id IS DISTINCT FROM OLD.related_medication_id THEN
            RAISE EXCEPTION 'possible_side_effect entries require a confirmed related medication';
        END IF;
    END IF;

    IF NEW.related_medication_id IS NOT NULL THEN
        IF TG_OP = 'INSERT' OR NEW.related_medication_id IS DISTINCT FROM OLD.related_medication_id THEN
            SELECT EXISTS (
                SELECT 1
                FROM public.timeline_events te
                WHERE te.id = NEW.related_medication_id
                  AND te.owner_user_id = NEW.user_id
                  AND te.event_type = 'medication'
                  AND te.is_verified = true
            ) INTO v_med_ok;

            IF v_med_ok IS DISTINCT FROM true THEN
                RAISE EXCEPTION 'related_medication_id must reference a confirmed medication owned by the same user';
            END IF;
        END IF;
    END IF;

    IF NEW.profile_id IS NOT NULL THEN
        IF TG_OP = 'INSERT' OR NEW.profile_id IS DISTINCT FROM OLD.profile_id THEN
            SELECT EXISTS (
                SELECT 1
                FROM public.family_members fm
                WHERE fm.id = NEW.profile_id
                  AND fm.owner_user_id = NEW.user_id
            ) INTO v_profile_ok;

            IF v_profile_ok IS DISTINCT FROM true THEN
                RAISE EXCEPTION 'profile_id must belong to the same user';
            END IF;
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_symptom_logs_validate_links ON public.symptom_logs;
CREATE TRIGGER trg_symptom_logs_validate_links
BEFORE INSERT OR UPDATE ON public.symptom_logs
FOR EACH ROW EXECUTE FUNCTION public.enforce_symptom_links_owner_and_confirmed();

-- Strict Row Level Security
ALTER TABLE public.symptom_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.symptom_logs FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS symptom_logs_owner_select ON public.symptom_logs;
CREATE POLICY symptom_logs_owner_select ON public.symptom_logs
    FOR SELECT TO authenticated
    USING (auth.uid() = user_id);

DROP POLICY IF EXISTS symptom_logs_owner_insert ON public.symptom_logs;
CREATE POLICY symptom_logs_owner_insert ON public.symptom_logs
    FOR INSERT TO authenticated
    WITH CHECK (
        auth.uid() = user_id
        AND (
            related_medication_id IS NULL
            OR EXISTS (
                SELECT 1
                FROM public.timeline_events te
                WHERE te.id = related_medication_id
                  AND te.owner_user_id = auth.uid()
                  AND te.event_type = 'medication'
                  AND te.is_verified = true
            )
        )
    );

DROP POLICY IF EXISTS symptom_logs_owner_update ON public.symptom_logs;
CREATE POLICY symptom_logs_owner_update ON public.symptom_logs
    FOR UPDATE TO authenticated
    USING (auth.uid() = user_id)
    WITH CHECK (
        auth.uid() = user_id
        AND (
            related_medication_id IS NULL
            OR EXISTS (
                SELECT 1
                FROM public.timeline_events te
                WHERE te.id = related_medication_id
                  AND te.owner_user_id = auth.uid()
                  AND te.event_type = 'medication'
                  AND te.is_verified = true
            )
        )
    );

DROP POLICY IF EXISTS symptom_logs_owner_delete ON public.symptom_logs;
CREATE POLICY symptom_logs_owner_delete ON public.symptom_logs
    FOR DELETE TO authenticated
    USING (auth.uid() = user_id);

-- SQL-level aggregation RPCs (SECURITY INVOKER so RLS applies strictly to caller)
CREATE OR REPLACE FUNCTION public.get_symptom_summary(
    p_user_id uuid DEFAULT auth.uid()
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY INVOKER
AS $$
DECLARE
    v_total integer;
    v_last_30 integer;
    v_severity jsonb;
    v_top jsonb;
    v_recent jsonb;
BEGIN
    IF p_user_id IS NULL OR (auth.uid() IS NOT NULL AND p_user_id <> auth.uid()) THEN
        RAISE EXCEPTION 'Unauthorized summary query';
    END IF;

    SELECT
        count(*)::integer,
        count(*) FILTER (WHERE occurred_at >= now() - interval '30 days')::integer
    INTO v_total, v_last_30
    FROM public.symptom_logs
    WHERE user_id = p_user_id;

    SELECT jsonb_build_object(
        'mild', count(*) FILTER (WHERE severity = 'mild')::integer,
        'moderate', count(*) FILTER (WHERE severity = 'moderate')::integer,
        'severe', count(*) FILTER (WHERE severity = 'severe')::integer
    )
    INTO v_severity
    FROM public.symptom_logs
    WHERE user_id = p_user_id;

    SELECT COALESCE(jsonb_agg(row_to_json(t)), '[]'::jsonb)
    INTO v_top
    FROM (
        SELECT
            min(symptom_name) AS symptom_name,
            count(*)::integer AS count
        FROM public.symptom_logs
        WHERE user_id = p_user_id
        GROUP BY lower(symptom_name)
        ORDER BY count(*) DESC, min(symptom_name) ASC
        LIMIT 5
    ) t;

    SELECT COALESCE(jsonb_agg(row_to_json(r)), '[]'::jsonb)
    INTO v_recent
    FROM (
        SELECT
            id, user_id, profile_id, symptom_name, description, severity,
            occurred_at, time_known, entry_type, related_medication_id,
            related_medication_name, notes, created_at, updated_at
        FROM public.symptom_logs
        WHERE user_id = p_user_id
        ORDER BY occurred_at DESC, id DESC
        LIMIT 5
    ) r;

    RETURN jsonb_build_object(
        'total_entries', COALESCE(v_total, 0),
        'entries_last_30_days', COALESCE(v_last_30, 0),
        'severity_counts', COALESCE(v_severity, '{"mild":0,"moderate":0,"severe":0}'::jsonb),
        'top_symptoms', v_top,
        'recent_entries', v_recent
    );
END;
$$;

CREATE OR REPLACE FUNCTION public.get_symptom_trends(
    p_user_id uuid,
    p_from date,
    p_to date,
    p_bucket text DEFAULT 'week',
    p_timezone text DEFAULT 'Asia/Kolkata'
)
RETURNS TABLE (
    bucket_start date,
    total_count integer,
    mild_count integer,
    moderate_count integer,
    severe_count integer
)
LANGUAGE plpgsql
SECURITY INVOKER
AS $$
DECLARE
    v_step interval;
    v_start_bucket timestamp;
    v_end_bucket timestamp;
BEGIN
    IF p_user_id IS NULL OR (auth.uid() IS NOT NULL AND p_user_id <> auth.uid()) THEN
        RAISE EXCEPTION 'Unauthorized trends query';
    END IF;
    IF p_bucket NOT IN ('day', 'week', 'month') THEN
        RAISE EXCEPTION 'Invalid bucket: %', p_bucket;
    END IF;
    IF (p_to - p_from) > 366 OR p_to < p_from THEN
        RAISE EXCEPTION 'Date range must be between 0 and 366 days';
    END IF;

    v_step := CASE p_bucket
        WHEN 'day' THEN interval '1 day'
        WHEN 'week' THEN interval '1 week'
        ELSE interval '1 month'
    END;

    v_start_bucket := date_trunc(p_bucket, p_from::timestamp);
    v_end_bucket := date_trunc(p_bucket, p_to::timestamp);

    RETURN QUERY
    WITH series AS (
        SELECT gs::date AS b_date
        FROM generate_series(v_start_bucket, v_end_bucket, v_step) AS gs
    ),
    agg AS (
        SELECT
            date_trunc(p_bucket, sl.occurred_at AT TIME ZONE p_timezone)::date AS b_date,
            count(*)::integer AS total_cnt,
            count(*) FILTER (WHERE sl.severity = 'mild')::integer AS mild_cnt,
            count(*) FILTER (WHERE sl.severity = 'moderate')::integer AS moderate_cnt,
            count(*) FILTER (WHERE sl.severity = 'severe')::integer AS severe_cnt
        FROM public.symptom_logs sl
        WHERE sl.user_id = p_user_id
          AND (sl.occurred_at AT TIME ZONE p_timezone)::date BETWEEN p_from AND p_to
        GROUP BY 1
    )
    SELECT
        s.b_date AS bucket_start,
        COALESCE(a.total_cnt, 0) AS total_count,
        COALESCE(a.mild_cnt, 0) AS mild_count,
        COALESCE(a.moderate_cnt, 0) AS moderate_count,
        COALESCE(a.severe_cnt, 0) AS severe_count
    FROM series s
    LEFT JOIN agg a ON a.b_date = s.b_date
    ORDER BY s.b_date ASC;
END;
$$;
