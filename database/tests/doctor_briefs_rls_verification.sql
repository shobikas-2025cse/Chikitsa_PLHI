-- Direct Postgres RLS verification for doctor_briefs
-- Run inside a rolled-back transaction: psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f database/tests/doctor_briefs_rls_verification.sql

BEGIN;

INSERT INTO auth.users (id, email)
VALUES
    ('11111111-1111-4111-8111-111111111111', 'synthetic-a@example.invalid'),
    ('22222222-2222-4222-8222-222222222222', 'synthetic-b@example.invalid')
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.doctor_briefs (id, user_id, generated_content, records_analysed, status, version)
VALUES (
    '55555555-5555-4555-8555-555555555555',
    '11111111-1111-4111-8111-111111111111',
    '{"ai_disclaimer":"AI-generated summary"}'::jsonb,
    2,
    'draft',
    1
);

SET LOCAL role authenticated;
SELECT set_config('request.jwt.claims', '{"sub":"22222222-2222-4222-8222-222222222222","role":"authenticated"}', true);

DO $$
DECLARE
    v_cnt integer;
BEGIN
    SELECT count(*) INTO v_cnt FROM public.doctor_briefs;
    IF v_cnt <> 0 THEN
        RAISE EXCEPTION 'RLS FAILURE: User B read % doctor_briefs from User A', v_cnt;
    END IF;
END $$;

ROLLBACK;
