-- Consolidated schema snapshot (matches migrations 0001 + 0002).
-- For production/staging deployments, apply versioned files in database/migrations/*.up.sql in order.
\i migrations/0001_initial_schema.up.sql
\i migrations/0002_rls_and_storage.up.sql
