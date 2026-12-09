-- Rollback 0003: Remove symptom_logs table, RLS policies, triggers, and RPC functions
DROP FUNCTION IF EXISTS public.get_symptom_trends(uuid, date, date, text, text);
DROP FUNCTION IF EXISTS public.get_symptom_summary(uuid);

DROP POLICY IF EXISTS symptom_logs_owner_delete ON public.symptom_logs;
DROP POLICY IF EXISTS symptom_logs_owner_update ON public.symptom_logs;
DROP POLICY IF EXISTS symptom_logs_owner_insert ON public.symptom_logs;
DROP POLICY IF EXISTS symptom_logs_owner_select ON public.symptom_logs;

DROP TRIGGER IF EXISTS trg_symptom_logs_validate_links ON public.symptom_logs;
DROP FUNCTION IF EXISTS public.enforce_symptom_links_owner_and_confirmed();

DROP TRIGGER IF EXISTS trg_symptom_logs_updated_at ON public.symptom_logs;
DROP FUNCTION IF EXISTS public.set_symptom_logs_updated_at();

DROP TABLE IF EXISTS public.symptom_logs;
