# Chikitsa database schema (Stages 7–8)

## Existing health tables

The project supplied the following health schema for backend integration. The repository's `database/schema.sql` contains no executable core-table DDL, and no migration defining these health tables is present here. Names, the UUID key/reference columns, and `verified`'s boolean type/default below are confirmed from the supplied schema; other SQL types, nullability, constraints, indexes, and deployed RLS policies are not documented because they are not available in repository migration files.

### `public.health_profiles`

| Column | Confirmed definition |
| --- | --- |
| `id` | UUID primary key |
| `user_id` | UUID referencing `auth.users.id` |
| `full_name` | Present; SQL type not recorded here |
| `date_of_birth` | Present; SQL type not recorded here |
| `gender` | Present; SQL type not recorded here |
| `created_at` | Present; SQL type not recorded here |

Relationship: one auth user may own health profiles through `user_id`.

### `public.medical_documents`

| Column | Confirmed definition |
| --- | --- |
| `id` | UUID primary key |
| `profile_id` | References `health_profiles.id` |
| `document_type` | Present; SQL type not recorded here |
| `file_name` | Present; SQL type not recorded here |
| `storage_path` | Present; SQL type not recorded here |
| `report_date` | Present; SQL type not recorded here |
| `extraction_status` | Present; SQL type not recorded here |
| `extracted_data` | Present; SQL type not recorded here |
| `created_at` | Present; SQL type not recorded here |

Relationship: a profile has medical documents through `profile_id`.

### `public.health_records`

| Column | Confirmed definition |
| --- | --- |
| `id` | UUID primary key |
| `document_id` | References `medical_documents.id` |
| `test_name` | Present; SQL type not recorded here |
| `value` | Present; SQL type not recorded here |
| `unit` | Present; SQL type not recorded here |
| `reference_min` | Present; SQL type not recorded here |
| `reference_max` | Present; SQL type not recorded here |
| `status` | Present; SQL type/domain not recorded here |
| `verified` | Boolean, default `false` |
| `created_at` | Present; SQL type not recorded here |

Relationship: a document has health records through `document_id`.

### Health-record access and RLS

The API validates the Supabase bearer token and uses a per-request Supabase client carrying that user JWT. Record, trend, dashboard, and comparison services explicitly scope profile reads by `health_profiles.user_id`, then follow the profile/document/record relationships. Health record reads filter `verified = true`. This application behavior does not establish which RLS policies are installed on the existing health tables. Their deployed RLS state and policy definitions must be checked in the shared Supabase project; they are not present in the checked-in schema/migrations. No service-role key is used for these user-scoped reads.

## Copilot chat-history migration

`database/migrations/20261209_chat_history.sql` is the repository's verified DDL for new chat tables. The application does not apply it automatically. Review and apply it separately to the intended Supabase project before using persistent chat history. This document and migration do not establish that it has been applied in any environment.

### `public.chat_sessions`

- `id uuid primary key default gen_random_uuid()`
- `user_id uuid not null references auth.users(id) on delete cascade`
- `created_at timestamptz not null default now()`
- `updated_at timestamptz not null default now()`
- Index `chat_sessions_user_updated_idx` on `(user_id, updated_at desc, id desc)`.
- RLS enabled. Policy `chat_sessions_owner_all` permits authenticated users to select/insert/update/delete only rows where `user_id = auth.uid()`; the same condition is enforced by `WITH CHECK`.
- Table privileges are revoked from `public`, `anon`, `authenticated`, and `service_role`, then `select, insert, update, delete` are granted to `authenticated` (RLS still applies).

### `public.chat_messages`

- `id uuid primary key default gen_random_uuid()`
- `session_id uuid not null references chat_sessions(id) on delete cascade`
- `role text not null check (role in ('user', 'assistant'))`
- `content text not null check (length(btrim(content)) > 0)`
- `sources jsonb not null default '[]'::jsonb check (jsonb_typeof(sources) = 'array')`
- `created_at timestamptz not null default now()`
- Index `chat_messages_session_created_idx` on `(session_id, created_at asc, id asc)`.
- RLS enabled. Select, insert, and delete policies require a parent session whose `user_id = auth.uid()`.
- Direct table privileges are revoked and `select, insert` are granted to `authenticated`. Session deletion cascades through the foreign key.

### Functions and transactional persistence

- Trigger `chat_messages_bump_session_timestamp` invokes `bump_chat_session_updated_at()` after each message insert. The trigger function advances the parent session's `updated_at`.
- `persist_chat_turn(uuid, text, text, jsonb default '[]')` is a `SECURITY INVOKER` function with an empty `search_path`. It requires `auth.uid()`, locks and checks ownership of the session, validates nonblank message contents and JSON-array sources, and inserts the user/assistant pair in one transaction with ordered timestamps.
- Execute privilege on the function is revoked from `public`, `anon`, `authenticated`, and `service_role`, then granted to `authenticated`. The invoker's JWT/RLS permissions remain in force.
