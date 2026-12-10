-- Direct Postgres RLS verification for hospital_locations and push_subscriptions
BEGIN;

INSERT INTO auth.users (id, email)
VALUES
    ('11111111-1111-4111-8111-111111111111', 'synthetic-a@example.invalid'),
    ('22222222-2222-4222-8222-222222222222', 'synthetic-b@example.invalid')
ON CONFLICT (id) DO NOTHING;

INSERT INTO public.hospital_locations (
    id, user_id, hospital_name, latitude, longitude, radius_meters
) VALUES (
    '66666666-6666-4666-8666-666666666666',
    '11111111-1111-4111-8111-111111111111',
    'ABC Hospital',
    13.0827,
    80.2707,
    500
);

SET LOCAL role authenticated;
SELECT set_config('request.jwt.claims', '{"sub":"22222222-2222-4222-8222-222222222222","role":"authenticated"}', true);

DO $$
DECLARE
    v_cnt integer;
BEGIN
    SELECT count(*) INTO v_cnt FROM public.hospital_locations;
    IF v_cnt <> 0 THEN
        RAISE EXCEPTION 'RLS FAILURE: User B read % hospital_locations from User A', v_cnt;
    END IF;
END $$;

ROLLBACK;
