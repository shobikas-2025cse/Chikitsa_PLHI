-- Rollback 0002: Remove RLS policies and storage policies
DROP POLICY IF EXISTS storage_health_docs_delete ON storage.objects;
DROP POLICY IF EXISTS storage_health_docs_insert ON storage.objects;
DROP POLICY IF EXISTS storage_health_docs_select ON storage.objects;

DROP POLICY IF EXISTS audit_logs_owner_select ON public.audit_logs;
DROP POLICY IF EXISTS user_ai_quotas_owner_select ON public.user_ai_quotas;
DROP POLICY IF EXISTS background_jobs_owner_select ON public.background_jobs;
DROP POLICY IF EXISTS share_links_owner_all ON public.share_links;
DROP POLICY IF EXISTS alerts_owner_update ON public.alerts;
DROP POLICY IF EXISTS alerts_owner_select ON public.alerts;
DROP POLICY IF EXISTS reminders_owner_all ON public.reminders;
DROP POLICY IF EXISTS timeline_events_owner_all ON public.timeline_events;
DROP POLICY IF EXISTS extractions_owner_all ON public.extractions;
DROP POLICY IF EXISTS documents_owner_all ON public.documents;
DROP POLICY IF EXISTS consent_records_owner_update ON public.consent_records;
DROP POLICY IF EXISTS consent_records_owner_insert ON public.consent_records;
DROP POLICY IF EXISTS consent_records_owner_select ON public.consent_records;
DROP POLICY IF EXISTS family_members_owner_all ON public.family_members;
DROP POLICY IF EXISTS profiles_owner_all ON public.profiles;
