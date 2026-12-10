-- Migration 0004: AI Doctor Briefs table, versioning, indexes, and strict RLS
CREATE TABLE IF NOT EXISTS public.doctor_briefs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    profile_id uuid REFERENCES public.family_members(id) ON DELETE SET NULL,
    generated_content jsonb NOT NULL DEFAULT '{}'::jsonb,
    source_record_references jsonb NOT NULL DEFAULT '[]'::jsonb,
    workflow_stages jsonb NOT NULL DEFAULT '[]'::jsonb,
    records_analysed integer NOT NULL DEFAULT 0 CHECK (records_analysed >= 0),
    covered_period_start date,
    covered_period_end date,
    patient_consultation_notes text CHECK (
        patient_consultation_notes IS NULL OR char_length(patient_consultation_notes) <= 4000
    ),
    status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'approved', 'insufficient_data')),
    version integer NOT NULL DEFAULT 1 CHECK (version >= 1),
    generated_at timestamptz NOT NULL DEFAULT now(),
    approved_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_doctor_briefs_user_version
    ON public.doctor_briefs(user_id, version DESC, generated_at DESC);
CREATE INDEX IF NOT EXISTS idx_doctor_briefs_user_status
    ON public.doctor_briefs(user_id, status);
CREATE INDEX IF NOT EXISTS idx_doctor_briefs_user_profile
    ON public.doctor_briefs(user_id, profile_id);

CREATE OR REPLACE FUNCTION public.set_doctor_briefs_updated_at()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_doctor_briefs_updated_at ON public.doctor_briefs;
CREATE TRIGGER trg_doctor_briefs_updated_at
BEFORE UPDATE ON public.doctor_briefs
FOR EACH ROW EXECUTE FUNCTION public.set_doctor_briefs_updated_at();

CREATE OR REPLACE FUNCTION public.enforce_doctor_brief_profile_owner()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_ok boolean;
BEGIN
    IF NEW.profile_id IS NOT NULL THEN
        SELECT EXISTS (
            SELECT 1
            FROM public.family_members fm
            WHERE fm.id = NEW.profile_id
              AND fm.owner_user_id = NEW.user_id
        ) INTO v_ok;

        IF v_ok IS DISTINCT FROM true THEN
            RAISE EXCEPTION 'profile_id must belong to the authenticated user';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_doctor_briefs_profile_owner ON public.doctor_briefs;
CREATE TRIGGER trg_doctor_briefs_profile_owner
BEFORE INSERT OR UPDATE ON public.doctor_briefs
FOR EACH ROW EXECUTE FUNCTION public.enforce_doctor_brief_profile_owner();

ALTER TABLE public.doctor_briefs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.doctor_briefs FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS doctor_briefs_owner_select ON public.doctor_briefs;
CREATE POLICY doctor_briefs_owner_select ON public.doctor_briefs
    FOR SELECT TO authenticated
    USING (auth.uid() = user_id);

DROP POLICY IF EXISTS doctor_briefs_owner_insert ON public.doctor_briefs;
CREATE POLICY doctor_briefs_owner_insert ON public.doctor_briefs
    FOR INSERT TO authenticated
    WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS doctor_briefs_owner_update ON public.doctor_briefs;
CREATE POLICY doctor_briefs_owner_update ON public.doctor_briefs
    FOR UPDATE TO authenticated
    USING (auth.uid() = user_id)
    WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS doctor_briefs_owner_delete ON public.doctor_briefs;
CREATE POLICY doctor_briefs_owner_delete ON public.doctor_briefs
    FOR DELETE TO authenticated
    USING (auth.uid() = user_id);
