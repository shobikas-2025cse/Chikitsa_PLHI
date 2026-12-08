-- Rollback 0001: Drop Chikitsa schema tables and trigger functions
DROP TRIGGER IF EXISTS trg_reminders_require_verified_extraction ON public.reminders;
DROP FUNCTION IF EXISTS public.enforce_verified_extraction_for_reminder();

DROP TRIGGER IF EXISTS trg_alerts_require_verified_event ON public.alerts;
DROP FUNCTION IF EXISTS public.enforce_verified_source_for_alert();

DROP TABLE IF EXISTS public.audit_logs;
DROP TABLE IF EXISTS public.user_ai_quotas;
DROP TABLE IF EXISTS public.background_jobs;
DROP TABLE IF EXISTS public.share_links;
DROP TABLE IF EXISTS public.alerts;
DROP TABLE IF EXISTS public.reminders;
DROP TABLE IF EXISTS public.timeline_events;
DROP TABLE IF EXISTS public.extractions;
DROP TABLE IF EXISTS public.documents;
DROP TABLE IF EXISTS public.consent_records;
DROP TABLE IF EXISTS public.family_members;
DROP TABLE IF EXISTS public.profiles;
