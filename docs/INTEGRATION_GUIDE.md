# Chikitsa Stages 7–8 Backend Integration Guide

This guide describes the current FastAPI implementation for verified health records, timeline, trends, comparison, dashboard summary, and Personal Health Copilot. The API uses the shared Supabase project; it does not create or migrate the core health tables at startup.

## Backend setup

Use Python 3.10 or newer from the repository root:

```powershell
py -m venv backend/.venv
.\backend\.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements.txt
Copy-Item backend/.env.example backend/.env
```

Edit `backend/.env` locally or set the same variables in the deployment secret manager. Never commit `.env` or put server credentials in browser configuration.

| Variable | Required | Purpose |
| --- | --- | --- |
| `SUPABASE_URL` | Yes | URL of the shared Supabase project. |
| `SUPABASE_ANON_KEY` | Yes | Project public/anon key used to initialize clients; never use a service-role key for user-owned queries. |
| `CORS_ALLOWED_ORIGINS` | Yes | Comma-separated exact browser origins, without paths. |
| `APP_ENVIRONMENT` | No (defaults to `development`) | Use `production` for deployed service validation. Production origins must be HTTPS and non-loopback. |
| `GEMINI_API_KEY` | Copilot only | Gemini Developer API key, kept on the backend only. |

Pydantic Settings resolves `backend/.env` from the location of `backend/config.py`, independent of the shell's working directory. The environment can override file values. Development example: `CORS_ALLOWED_ORIGINS=http://localhost:5173`. Production must explicitly list only deployed HTTPS frontend origins. CORS allows `GET`, `POST`, `PUT`, `PATCH`, `DELETE`, and `OPTIONS`; headers are `Authorization`, `Content-Type`, and `Accept`; credentialed cookies are disabled.

## Run the API

From the repository root:

```powershell
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

Health check: `GET http://127.0.0.1:8000/api/v1/health`. Interactive OpenAPI: `http://127.0.0.1:8000/docs`.

## Authentication and RLS

The frontend sends the current Supabase access token as `Authorization: Bearer <access_token>`. FastAPI validates it server-side using Supabase Auth. User-data routes get a new request-scoped Supabase client configured with that caller's JWT, so PostgREST applies the caller's RLS identity. Services additionally scope health profiles by the authenticated user's ID and traverse profile → document → record relationships. Verified-record features filter `verified = true`. Do not substitute a service-role key or trust a user ID supplied by the browser.

## Frontend token integration

`frontend/src/auth/accessTokenProvider.ts` supplies `setAccessTokenProvider()`, and the Axios API client invokes the registered provider for every request before attaching the bearer header. The current repository does not contain the shared Supabase browser client/auth provider or an active call to `setAccessTokenProvider()`. Once the shared auth provider/client is added by its owning team, connect it there (do not create a second client). Integration shape:

```ts
// `sharedSupabaseClient` represents the application's existing shared client.
setAccessTokenProvider(async () => {
  const { data, error } = await sharedSupabaseClient.auth.getSession();
  if (error) return null;
  return data.session?.access_token ?? null;
});
```

Register this in the shared auth bootstrap/provider, not in a health page. The callback is queried per request so it can supply a refreshed token; a missing session causes the API request to fail as authentication-required. Do not store or hardcode access tokens.

Frontend API settings are `VITE_API_BASE_URL` and `VITE_USE_MOCK_DATA` in `frontend/.env`. The current mock flag defaults to enabled; set `VITE_USE_MOCK_DATA=false` to call the live backend. For local development, the API base is normally `http://localhost:8000/api/v1`.

## API usage

All routes below `/api/v1` require a Supabase bearer token except `/health`.

```http
GET /api/v1/dashboard/summary
Authorization: Bearer <access_token>
```

Other Health Intelligence endpoints:

- `GET /api/v1/records?limit=50&offset=0` — verified records, newest report date first.
- `GET /api/v1/trends?test_name=Glucose&start_date=2025-01-01&end_date=2025-12-31` — verified numeric readings, oldest first, grouped by unit.
- `GET /api/v1/comparison?previous_document_id=<uuid>&latest_document_id=<uuid>` — compare two owned documents; units must match and duplicates are left ambiguous.
- `POST /api/v1/assistant/chat` with `{"question":"...","session_id":null}` — grounded copilot answer and source references. Supply an owned `session_id` to include a bounded recent conversation context and continue that session.
- `GET /api/v1/assistant/sessions`, `GET /api/v1/assistant/sessions/{session_id}`, `POST /api/v1/assistant/sessions`, and `DELETE /api/v1/assistant/sessions/{session_id}` — persistent chat history operations.

See [API_CONTRACT.md](API_CONTRACT.md) for parameters, response examples, and error status details.

## Gemini Copilot configuration

The Copilot uses `google-genai` from `backend/requirements.txt`, model `gemini-3.8-flash`, and the backend-only `GEMINI_API_KEY`. Without a configured key, chat returns `503`; configure the key in `backend/.env` or a secret manager. The prompt contains only caller-scoped verified records and bounded prior messages. Conversation history is treated as untrusted context, not as evidence; generated source IDs and numeric claims are validated against the verified record set. Chat turns are generated before persistence and both messages are written atomically using the `persist_chat_turn` RPC.

## Database prerequisites

The health tables (`health_profiles`, `medical_documents`, and `health_records`) are an existing shared-project schema supplied to the implementation; this repository does not include their complete DDL or RLS policy definitions. Do not create duplicates. Verify their deployed RLS policies with the database owner.

Persistent Copilot history requires review and manual application of `database/migrations/20261209_chat_history.sql`. The application, unit tests, and startup process do not run this migration. The migration defines `chat_sessions`, `chat_messages`, owner RLS, indexes, timestamp trigger, and atomic persistence RPC. See [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md); applying it to a live project is a separate database-owner operation.

## Local checks

The backend's unittest suite uses mocked Supabase/Gemini responses. Run:

```powershell
python -m unittest discover -s backend/tests -v
python -m compileall -q backend
```

These checks do not verify live credentials, deployed RLS policies, whether migrations have been applied, or live Gemini availability.
