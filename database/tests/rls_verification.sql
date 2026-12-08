-- RLS Cross-User Isolation Verification Script (run inside a transaction and rollback)
-- Usage in Supabase Postgres / psql: psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f database/tests/rls_verification.sql

BEGIN;

-- Create two synthetic test users in auth.users
INSERT INTO auth.users (id, email)
VALUES
    ('11111111-1111-1111-1111-111111111111', 'synthetic-user-a@example.invalid'),
    ('22222222-2222-2222-2222-222222222222', 'synthetic-user-b@example.invalid')
ON CONFLICT (id) DO NOTHING;

-- Seed User A data as service_role
INSERT INTO public.profiles (id, full_name)
VALUES ('11111111-1111-1111-1111-111111111111', 'User A')
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.documents (
    id, owner_user_id, document_type, storage_path,
    original_filename_sanitized, mime_type, byte_size, sha256_hex
) VALUES (
    'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',
    '11111111-1111-1111-1111-111111111111',
    'prescription',
    '11111111-1111-1111-1111-111111111111/doc1.pdf',
    'doc1.pdf',
    'application/pdf',
    1024,
    repeat('a', 64)
);

-- Switch to authenticated role acting as User B
SET LOCAL role authenticated;
SELECT set_config('request.jwt.claims', '{"sub":"22222222-2222-2222-2222-222222222222","role":"authenticated"}', true);

DO $$
DECLARE
    v_count integer;
BEGIN
    SELECT count(*) INTO v_count FROM public.documents WHERE owner_user_id = '11111111-1111-1111-1111-111111111111';
    IF v_count <> 0 THEN
        RAISE EXCEPTION 'RLS FAILURE: User B could read % of User A documents', v_count;
    END IF;

    BEGIN
        INSERT INTO public.documents (
            owner_user_id, document_type, storage_path,
            original_filename_sanitized, mime_type, byte_size, sha256_hex
        ) VALUES (
            '11111111-1111-1111-1111-111111111111',
            'lab_report',
            '11111111-1111-1111-1111-111111111111/forged.pdf',
            'forged.pdf',
            'application/pdf',
            512,
            repeat('b', 64)
        );
        RAISE EXCEPTION 'RLS FAILURE: User B was allowed to insert document under User A owner_user_id';
    EXCEPTION WHEN insufficient_privilege THEN
        -- Expected
        NULL;
    END;
END $$;

ROLLBACK;
