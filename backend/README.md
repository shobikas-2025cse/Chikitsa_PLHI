# Chikitsa backend

Shared FastAPI foundation for team modules. The app uses the shared Supabase project's URL and public anon key. Supabase Auth validates bearer access tokens; user data clients attach the validated user JWT to PostgREST so database Row Level Security sees the user's identity. Do not use a service-role key for user-owned operations.

## Setup

Use Python 3.11.9 or follow the [Docker quick start](../README.md). From the repository root:

```powershell
py -3.11 -m venv backend/.venv
.\backend\.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements.txt
if (!(Test-Path backend/.env)) { Copy-Item backend/.env.example backend/.env }
```

Set `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `APP_ENVIRONMENT`, and `CORS_ALLOWED_ORIGINS` in `backend/.env`. Use the shared project's anon/public key, never a service-role key. `.env` files are ignored by the repository Git configuration.

The authenticated Personal Health Copilot also requires `GEMINI_API_KEY`. Create a Gemini Developer API key and set it only in `backend/.env` or your deployment secret manager; never expose it to the frontend or commit a real key. Install backend dependencies with `python -m pip install -r backend/requirements.txt`. The Copilot currently uses the `google-genai` Python SDK and the `gemini-3.5-flash-lite` model.

`CORS_ALLOWED_ORIGINS` is required and accepts comma-separated exact origins without paths. Configure `http://localhost:5173` explicitly for local development. In production, set `APP_ENVIRONMENT=production` and configure only the deployed frontend's HTTPS origin(s); localhost, wildcard, HTTP, and malformed origins are rejected. Bearer-token requests do not use browser cookies, so CORS credentials are disabled. Methods and headers are restricted to the API's expected HTTP methods and `Authorization`, `Content-Type`, and `Accept`.

## Run

From the repository root with the environment active:

```powershell
uvicorn backend.main:app --reload
```

The API prefix is `/api/v1`; the public health check is `GET http://localhost:8000/api/v1/health`. OpenAPI is at `/docs`.

The Personal Health Copilot endpoint is `POST /api/v1/assistant/chat` and requires a Supabase bearer access token. It accepts `{"question": "..."}` and returns an answer, whether the verified evidence was sufficient, and source references.

Persistent Copilot history adds `GET /api/v1/assistant/sessions`, `GET /api/v1/assistant/sessions/{session_id}`, `POST /api/v1/assistant/sessions`, and `DELETE /api/v1/assistant/sessions/{session_id}`. Chat accepts an optional `session_id` to continue an owned session and returns the session ID with the existing answer fields. List and detail endpoints accept bounded `limit` and nonnegative `offset` parameters.

Before using persistent history against Supabase, review and manually apply `database/migrations/20261209_chat_history.sql` to the intended project. The migration is not executed by the application or test suite; this repository change does not mean the live database has been migrated.

## Team integration

Import `get_authenticated_user` for the validated Supabase identity and `get_current_user_supabase_client` for requests that must run under the user's JWT and database RLS permissions. Every user-data query must still scope ownership according to the module's data model.

### Register a team router

1. Define the team's `APIRouter` in its own `backend/routes/<module>.py` file.
2. Add one import and `api_router.include_router(<module>_router)` call in `backend/api_router.py`.

`backend/main.py` includes this aggregator once at the shared `/api/v1` prefix, so team routes should not add their own prefix there. Keep module routes, schemas, and services in their matching directories. No teammate-owned module routes are part of this foundation change.
