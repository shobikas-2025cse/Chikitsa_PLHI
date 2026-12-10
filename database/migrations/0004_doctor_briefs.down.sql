-- Rollback 0004: Drop doctor_briefs table, policies, triggers, and functions
DROP POLICY IF EXISTS doctor_briefs_owner_delete ON public.doctor_briefs;
DROP POLICY IF EXISTS doctor_briefs_owner_update ON public.doctor_briefs;
DROP POLICY IF EXISTS doctor_briefs_owner_insert ON public.doctor_briefs;
DROP POLICY IF EXISTS doctor_briefs_owner_select ON public.doctor_briefs;

DROP TRIGGER IF EXISTS trg_doctor_briefs_profile_owner ON public.doctor_briefs;
DROP FUNCTION IF EXISTS public.enforce_doctor_brief_profile_owner();

DROP TRIGGER IF EXISTS trg_doctor_briefs_updated_at ON public.doctor_briefs;
DROP FUNCTION IF EXISTS public.set_doctor_briefs_updated_at();

DROP TABLE IF EXISTS public.doctor_briefs;
