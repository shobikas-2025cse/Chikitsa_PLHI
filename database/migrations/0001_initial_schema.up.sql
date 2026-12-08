-- Migration 0001: Initial Chikitsa longitudinal health schema
-- Region target: Supabase ap-south-1 (Mumbai)
-- Apply via Supabase CLI or psql in staging before production.

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. User profiles
CREATE TABLE IF NOT EXISTS public.profiles (
    id uuid PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    full_name text NOT NULL DEFAULT '',
    phone_hash text,
    date_of_birth date,
    is_minor boolean NOT NULL DEFAULT false,
    guardian_user_id uuid REFERENCES auth.users(id) ON DELETE SET NULL,
    preferred_language text NOT NULL DEFAULT 'en',
    data_region text NOT NULL DEFAULT 'ap-south-1',
    retention_days integer NOT NULL DEFAULT 1825 CHECK (retention_days BETWEEN 30 AND 3650),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

-- 2. Family member sub-profiles owned by an authenticated adult account
CREATE TABLE IF NOT EXISTS public.family_members (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    display_name text NOT NULL CHECK (char_length(display_name) BETWEEN 1 AND 120),
    relationship text NOT NULL CHECK (relationship IN ('self','spouse','child','parent','other')),
    date_of_birth date,
    is_minor boolean NOT NULL DEFAULT false,
    guardian_consent_recorded boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_family_members_owner ON public.family_members(owner_user_id);

-- 3. DPDP Act 2023 versioned consent records
CREATE TABLE IF NOT EXISTS public.consent_records (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    consent_type text NOT NULL CHECK (consent_type IN ('signup','document_upload','ai_processing','caregiver_share')),
    consent_version text NOT NULL,
    privacy_policy_version text NOT NULL,
    terms_version text NOT NULL,
    granted boolean NOT NULL,
    purpose text NOT NULL,
    ai_provider_disclosed boolean NOT NULL DEFAULT false,
    ip_hash text,
    user_agent_hash text,
    granted_at timestamptz NOT NULL DEFAULT now(),
    withdrawn_at timestamptz
);
CREATE INDEX IF NOT EXISTS idx_consent_records_user ON public.consent_records(user_id, consent_type, granted_at DESC);

-- 4. Uploaded medical documents metadata (files live in private Supabase Storage)
CREATE TABLE IF NOT EXISTS public.documents (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    family_member_id uuid REFERENCES public.family_members(id) ON DELETE CASCADE,
    document_type text NOT NULL CHECK (document_type IN ('prescription','lab_report','bill','discharge_summary','other')),
    storage_bucket text NOT NULL DEFAULT 'health-documents',
    storage_path text NOT NULL UNIQUE,
    original_filename_sanitized text NOT NULL,
    mime_type text NOT NULL CHECK (mime_type IN ('image/jpeg','image/png','application/pdf')),
    byte_size integer NOT NULL CHECK (byte_size > 0 AND byte_size <= 10485760),
    sha256_hex text NOT NULL CHECK (char_length(sha256_hex) = 64),
    extraction_status text NOT NULL DEFAULT 'pending'
        CHECK (extraction_status IN ('pending','processing','awaiting_verification','verified','failed','rejected')),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_documents_owner_created ON public.documents(owner_user_id, created_at DESC);

-- 5. AI extractions (MUST remain unverified until explicit user confirmation)
CREATE TABLE IF NOT EXISTS public.extractions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    document_id uuid NOT NULL REFERENCES public.documents(id) ON DELETE CASCADE,
    model_name text NOT NULL,
    raw_extracted_json jsonb NOT NULL DEFAULT '{}'::jsonb,
    verified_json jsonb,
    verification_status text NOT NULL DEFAULT 'unverified'
        CHECK (verification_status IN ('unverified','verified','rejected')),
    verified_by uuid REFERENCES auth.users(id) ON DELETE SET NULL,
    verified_at timestamptz,
    error_code text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_extractions_doc ON public.extractions(document_id);
CREATE INDEX IF NOT EXISTS idx_extractions_owner ON public.extractions(owner_user_id, verification_status);

-- 6. Longitudinal timeline events
CREATE TABLE IF NOT EXISTS public.timeline_events (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    family_member_id uuid REFERENCES public.family_members(id) ON DELETE CASCADE,
    source_document_id uuid REFERENCES public.documents(id) ON DELETE SET NULL,
    source_extraction_id uuid REFERENCES public.extractions(id) ON DELETE SET NULL,
    event_type text NOT NULL CHECK (event_type IN ('consultation','lab','medication','billing','note')),
    title text NOT NULL CHECK (char_length(title) BETWEEN 1 AND 200),
    event_date date NOT NULL,
    summary_text text,
    metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
    is_verified boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_timeline_owner_date ON public.timeline_events(owner_user_id, event_date DESC);

-- 7. User-confirmed reminders (cannot be activated from unverified AI output)
CREATE TABLE IF NOT EXISTS public.reminders (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    family_member_id uuid REFERENCES public.family_members(id) ON DELETE CASCADE,
    source_extraction_id uuid REFERENCES public.extractions(id) ON DELETE SET NULL,
    title text NOT NULL CHECK (char_length(title) BETWEEN 1 AND 200),
    schedule_type text NOT NULL CHECK (schedule_type IN ('once','daily','weekly','monthly')),
    due_at timestamptz NOT NULL,
    status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','completed','paused','cancelled')),
    created_by_rule text NOT NULL DEFAULT 'user_confirmed',
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_reminders_owner_due ON public.reminders(owner_user_id, due_at);

-- 8. Deterministic clinical rule alerts (only evaluated against verified timeline events)
CREATE TABLE IF NOT EXISTS public.alerts (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    family_member_id uuid REFERENCES public.family_members(id) ON DELETE CASCADE,
    timeline_event_id uuid NOT NULL REFERENCES public.timeline_events(id) ON DELETE CASCADE,
    rule_code text NOT NULL,
    severity text NOT NULL CHECK (severity IN ('info','warning','critical')),
    message text NOT NULL,
    acknowledged boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_alerts_owner ON public.alerts(owner_user_id, acknowledged, created_at DESC);

-- 9. Permissioned doctor summary share links (hashed tokens only, time-bounded, revocable)
CREATE TABLE IF NOT EXISTS public.share_links (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    family_member_id uuid REFERENCES public.family_members(id) ON DELETE CASCADE,
    token_hash text NOT NULL UNIQUE,
    scope text NOT NULL CHECK (scope IN ('doctor_summary','selected_events')),
    included_event_ids uuid[] NOT NULL DEFAULT '{}',
    expires_at timestamptz NOT NULL,
    revoked_at timestamptz,
    access_count integer NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_share_links_owner ON public.share_links(owner_user_id, created_at DESC);

-- 10. Non-blocking background extraction jobs
CREATE TABLE IF NOT EXISTS public.background_jobs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    job_type text NOT NULL CHECK (job_type IN ('document_extraction','data_export','account_deletion')),
    resource_id uuid,
    status text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','running','succeeded','failed')),
    error_message text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_jobs_owner ON public.background_jobs(owner_user_id, created_at DESC);

-- 11. Per-user daily AI quota counter
CREATE TABLE IF NOT EXISTS public.user_ai_quotas (
    user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    quota_date date NOT NULL,
    ai_requests_count integer NOT NULL DEFAULT 0 CHECK (ai_requests_count >= 0),
    PRIMARY KEY (user_id, quota_date)
);

-- 12. Security & privacy audit logs (NO health content / PHI stored here)
CREATE TABLE IF NOT EXISTS public.audit_logs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid REFERENCES auth.users(id) ON DELETE SET NULL,
    action text NOT NULL,
    resource_type text NOT NULL,
    resource_id text,
    outcome text NOT NULL CHECK (outcome IN ('success','denied','error')),
    metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_audit_logs_user_created ON public.audit_logs(user_id, created_at DESC);

-- Safety triggers: prevent unverified AI outputs from feeding alerts or extraction-linked reminders
CREATE OR REPLACE FUNCTION public.enforce_verified_source_for_alert()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_verified boolean;
BEGIN
    SELECT is_verified INTO v_verified
    FROM public.timeline_events
    WHERE id = NEW.timeline_event_id AND owner_user_id = NEW.owner_user_id;

    IF v_verified IS DISTINCT FROM true THEN
        RAISE EXCEPTION 'Alerts can only reference verified timeline events owned by the same user';
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_alerts_require_verified_event ON public.alerts;
CREATE TRIGGER trg_alerts_require_verified_event
BEFORE INSERT OR UPDATE ON public.alerts
FOR EACH ROW EXECUTE FUNCTION public.enforce_verified_source_for_alert();

CREATE OR REPLACE FUNCTION public.enforce_verified_extraction_for_reminder()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_status text;
BEGIN
    IF NEW.source_extraction_id IS NOT NULL THEN
        SELECT verification_status INTO v_status
        FROM public.extractions
        WHERE id = NEW.source_extraction_id AND owner_user_id = NEW.owner_user_id;

        IF v_status IS DISTINCT FROM 'verified' THEN
            RAISE EXCEPTION 'Reminders linked to AI extractions require verified extraction status';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_reminders_require_verified_extraction ON public.reminders;
CREATE TRIGGER trg_reminders_require_verified_extraction
BEFORE INSERT OR UPDATE ON public.reminders
FOR EACH ROW EXECUTE FUNCTION public.enforce_verified_extraction_for_reminder();
