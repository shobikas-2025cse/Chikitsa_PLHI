# Chikitsa Integration & Local Development Guide

## Local Backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
$env:PYTHONPATH=".."
$env:APP_ENV="development"
uvicorn backend.main:app --host 127.0.0.1 --port 8080 --reload
```

## Local Frontend
```powershell
cd frontend
npm ci
npm run dev
```

## Architecture Boundaries
- Frontend holds **only** `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`, `VITE_API_BASE_URL`, and optional `VITE_SENTRY_DSN`.
- `GEMINI_API_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, and `SUPABASE_JWT_SECRET` live strictly on the backend via GCP Secret Manager.
- Uploaded files enter the private `health-documents` bucket and are accessed strictly via short-lived signed URLs (`120s`).
