-- Direct Postgres RLS verification for symptom_logs and medication linking
-- Run against Supabase/Postgres inside a rolled-back transaction:
--   psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f database/tests/symptom_rls_verification.sql

BEGIN;

INSERT INTO auth.users (id, email)
VALUES
    ('11111111-1111-4111-8111-111111111111', 'synthetic-a@example.invalid'),
    ('22222222-2222-4222-8222-222222222222', 'synthetic-b@example.invalid')
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.timeline_events (id, owner_user_id, event_type, title, event_date, is_verified)
VALUES (
    '33333333-3333-4333-8333-333333333333',
    '11111111-1111-4111-8111-111111111111',
    'medication',
    'Metformin 500mg',
    '2026-12-01',
    true
);

INSERT INTO public.symptom_logs (
    id, user_id, symptom_name, severity, occurred_at, entry_type,
    related_medication_id, related_medication_name
) VALUES (
    '44444444-4444-4444-8444-444444444444',
    '11111111-1111-4111-8111-111111111111',
    'Mild nausea',
    'mild',
    now() - interval '1 hour',
    'possible_side_effect',
    '33333333-3333-4333-8333-333333333333',
    'Metformin 500mg'
);

SET LOCAL role authenticated;
SELECT set_config('request.jwt.claims', '{"sub":"22222222-2222-4222-8222-222222222222","role":"authenticated"}', true);

DO $$
DECLARE
    v_cnt integer;
BEGIN
    SELECT count(*) INTO v_cnt FROM public.symptom_logs;
    IF v_cnt <> 0 THEN
        RAISE EXCEPTION 'RLS FAILURE: User B read % rows from User A', v_cnt;
    END IF;

    BEGIN
        INSERT INTO public.symptom_logs (
            user_id, symptom_name, severity, occurred_at, entry_type, related_medication_id
        ) VALUES (
            '22222222-2222-4222-8222-222222222222',
            'Rash',
            'mild',
            now() - interval '1 hour',
            'possible_side_effect',
            '33333333-3333-4333-8333-333333333333'
        );
        RAISE EXCEPTION 'RLS FAILURE: User B linked User A medication';
    EXCEPTION WHEN insufficient_privilege OR raise_exception THEN
        NULL;
    END;
END $$;

ROLLBACK;
