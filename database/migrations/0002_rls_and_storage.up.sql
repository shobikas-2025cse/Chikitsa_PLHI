-- Migration 0002: Enforce Row Level Security (RLS) on all tables and private Storage bucket policies

-- Enable and FORCE RLS on every user-data table
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.profiles FORCE ROW LEVEL SECURITY;

ALTER TABLE public.family_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.family_members FORCE ROW LEVEL SECURITY;

ALTER TABLE public.consent_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.consent_records FORCE ROW LEVEL SECURITY;

ALTER TABLE public.documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.documents FORCE ROW LEVEL SECURITY;

ALTER TABLE public.extractions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.extractions FORCE ROW LEVEL SECURITY;

ALTER TABLE public.timeline_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.timeline_events FORCE ROW LEVEL SECURITY;

ALTER TABLE public.reminders ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.reminders FORCE ROW LEVEL SECURITY;

ALTER TABLE public.alerts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.alerts FORCE ROW LEVEL SECURITY;

ALTER TABLE public.share_links ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.share_links FORCE ROW LEVEL SECURITY;

ALTER TABLE public.background_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.background_jobs FORCE ROW LEVEL SECURITY;

ALTER TABLE public.user_ai_quotas ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_ai_quotas FORCE ROW LEVEL SECURITY;

ALTER TABLE public.audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_logs FORCE ROW LEVEL SECURITY;

-- Profiles: strictly own row
DROP POLICY IF EXISTS profiles_owner_all ON public.profiles;
CREATE POLICY profiles_owner_all ON public.profiles
    FOR ALL TO authenticated
    USING (auth.uid() = id)
    WITH CHECK (auth.uid() = id);

-- Family members: strictly owner_user_id = auth.uid()
DROP POLICY IF EXISTS family_members_owner_all ON public.family_members;
CREATE POLICY family_members_owner_all ON public.family_members
    FOR ALL TO authenticated
    USING (auth.uid() = owner_user_id)
    WITH CHECK (auth.uid() = owner_user_id);

-- Consent records: user can read/insert/withdraw own consent; cannot delete audit trail directly
DROP POLICY IF EXISTS consent_records_owner_select ON public.consent_records;
CREATE POLICY consent_records_owner_select ON public.consent_records
    FOR SELECT TO authenticated
    USING (auth.uid() = user_id);

DROP POLICY IF EXISTS consent_records_owner_insert ON public.consent_records;
CREATE POLICY consent_records_owner_insert ON public.consent_records
    FOR INSERT TO authenticated
    WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS consent_records_owner_update ON public.consent_records;
CREATE POLICY consent_records_owner_update ON public.consent_records
    FOR UPDATE TO authenticated
    USING (auth.uid() = user_id)
    WITH CHECK (auth.uid() = user_id);

-- Documents: strictly owner_user_id = auth.uid()
DROP POLICY IF EXISTS documents_owner_all ON public.documents;
CREATE POLICY documents_owner_all ON public.documents
    FOR ALL TO authenticated
    USING (auth.uid() = owner_user_id)
    WITH CHECK (auth.uid() = owner_user_id);

-- Extractions: strictly owner_user_id = auth.uid()
DROP POLICY IF EXISTS extractions_owner_all ON public.extractions;
CREATE POLICY extractions_owner_all ON public.extractions
    FOR ALL TO authenticated
    USING (auth.uid() = owner_user_id)
    WITH CHECK (auth.uid() = owner_user_id);

-- Timeline events: strictly owner_user_id = auth.uid()
DROP POLICY IF EXISTS timeline_events_owner_all ON public.timeline_events;
CREATE POLICY timeline_events_owner_all ON public.timeline_events
    FOR ALL TO authenticated
    USING (auth.uid() = owner_user_id)
    WITH CHECK (auth.uid() = owner_user_id);

-- Reminders: strictly owner_user_id = auth.uid()
DROP POLICY IF EXISTS reminders_owner_all ON public.reminders;
CREATE POLICY reminders_owner_all ON public.reminders
    FOR ALL TO authenticated
    USING (auth.uid() = owner_user_id)
    WITH CHECK (auth.uid() = owner_user_id);

-- Alerts: user can read and acknowledge own alerts
DROP POLICY IF EXISTS alerts_owner_select ON public.alerts;
CREATE POLICY alerts_owner_select ON public.alerts
    FOR SELECT TO authenticated
    USING (auth.uid() = owner_user_id);

DROP POLICY IF EXISTS alerts_owner_update ON public.alerts;
CREATE POLICY alerts_owner_update ON public.alerts
    FOR UPDATE TO authenticated
    USING (auth.uid() = owner_user_id)
    WITH CHECK (auth.uid() = owner_user_id);

-- Share links: strictly owner_user_id = auth.uid()
DROP POLICY IF EXISTS share_links_owner_all ON public.share_links;
CREATE POLICY share_links_owner_all ON public.share_links
    FOR ALL TO authenticated
    USING (auth.uid() = owner_user_id)
    WITH CHECK (auth.uid() = owner_user_id);

-- Background jobs: owner can read own job status
DROP POLICY IF EXISTS background_jobs_owner_select ON public.background_jobs;
CREATE POLICY background_jobs_owner_select ON public.background_jobs
    FOR SELECT TO authenticated
    USING (auth.uid() = owner_user_id);

-- AI quotas: owner can read own quota usage
DROP POLICY IF EXISTS user_ai_quotas_owner_select ON public.user_ai_quotas;
CREATE POLICY user_ai_quotas_owner_select ON public.user_ai_quotas
    FOR SELECT TO authenticated
    USING (auth.uid() = user_id);

-- Audit logs: owner can read own non-PHI security audit trail; writes only via backend service_role
DROP POLICY IF EXISTS audit_logs_owner_select ON public.audit_logs;
CREATE POLICY audit_logs_owner_select ON public.audit_logs
    FOR SELECT TO authenticated
    USING (auth.uid() = user_id);

-- Private Storage bucket (never public)
INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES (
    'health-documents',
    'health-documents',
    false,
    10485760,
    ARRAY['image/jpeg', 'image/png', 'application/pdf']
)
ON CONFLICT (id) DO UPDATE SET
    public = false,
    file_size_limit = EXCLUDED.file_size_limit,
    allowed_mime_types = EXCLUDED.allowed_mime_types;

-- Storage objects RLS: path MUST start with <auth.uid()>/...
DROP POLICY IF EXISTS storage_health_docs_select ON storage.objects;
CREATE POLICY storage_health_docs_select ON storage.objects
    FOR SELECT TO authenticated
    USING (
        bucket_id = 'health-documents'
        AND (storage.foldername(name))[1] = auth.uid()::text
    );

DROP POLICY IF EXISTS storage_health_docs_insert ON storage.objects;
CREATE POLICY storage_health_docs_insert ON storage.objects
    FOR INSERT TO authenticated
    WITH CHECK (
        bucket_id = 'health-documents'
        AND (storage.foldername(name))[1] = auth.uid()::text
    );

DROP POLICY IF EXISTS storage_health_docs_delete ON storage.objects;
CREATE POLICY storage_health_docs_delete ON storage.objects
    FOR DELETE TO authenticated
    USING (
        bucket_id = 'health-documents'
        AND (storage.foldername(name))[1] = auth.uid()::text
    );
