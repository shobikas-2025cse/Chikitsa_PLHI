# Chikitsa AI

Chikitsa brings health records together over time for individuals and families. Users can upload PDFs and images, review extracted lab results and prescriptions, confirm records, compare reports, explore trends, ask the health copilot questions and share selected information with a doctor through an expiring QR link.

## Start with Docker Desktop

Install Git and Docker Desktop with Linux containers enabled. Start Docker Desktop. Ask the project owner for access to a **development** Supabase project with the Stage 9 schema, policies and storage in place. Docker supplies Python, Node, OCR and application packages.

Run these commands in PowerShell after the team publishes the setup branch. Once merged, omit `--branch feature/docker-team-setup` to use the default branch.

```powershell
git clone --branch feature/docker-team-setup https://github.com/shobikas-2025cse/Chikitsa_PLHI.git
Set-Location Chikitsa_PLHI
if (!(Test-Path backend/.env)) { Copy-Item backend/.env.example backend/.env }
if (!(Test-Path frontend/.env)) { Copy-Item frontend/.env.example frontend/.env }
notepad backend/.env
notepad frontend/.env
```

Save the settings below. Then run from the folder containing `compose.yaml`.

```powershell
docker compose config --quiet
docker compose up --build
```

Open [Chikitsa](http://localhost:5173), [API health](http://localhost:8000/api/v1/health) and [interactive API docs](http://localhost:8000/docs). Health should return `{"status":"ok"}`. Wait for `CPU OCR worker ready` before trying scans. Sign in with a development account and use synthetic reports.

## Configuration

| File | Variable | Value or purpose |
| --- | --- | --- |
| backend/.env | SUPABASE_URL, SUPABASE_ANON_KEY | Required development project URL and public anon key |
| backend/.env | APP_ENVIRONMENT | development locally |
| backend/.env | CORS_ALLOWED_ORIGINS | http://localhost:5173 or a comma-separated list of exact frontend origins |
| backend/.env | GEMINI_API_KEY | Required for Gemini extraction, missing-field recovery and AI copilot responses. Local OCR runs independently |
| backend/.env | GEMINI_MODEL | Keep the current default gemini-3.5-flash-lite |
| backend/.env | DOCTOR_SHARE_SERVICE_ROLE_KEY | Server-only privileged key for doctor sharing, from the same project. Leave empty when disabled |
| frontend/.env | VITE_SUPABASE_URL, VITE_SUPABASE_ANON_KEY | Same development URL and public anon key |
| frontend/.env | VITE_API_BASE_URL | http://localhost:8000/api/v1 |
| frontend/.env | VITE_PUBLIC_FRONTEND_URL | http://localhost:5173 for QR links, defaults to browser origin if empty |

All Vite values are public. Keep privileged keys out of the browser, Git, build arguments and screenshots. Request separate development credentials where possible. The browser uses host addresses. Compose service names resolve only inside its network.

## Architecture

```mermaid
flowchart LR
  User[Patient or doctor] --> UI[React 19 + TypeScript / Vite]
  UI -->|Auth| Auth[Supabase Auth]
  UI -->|HTTP /api/v1| API[FastAPI / Uvicorn]
  API -->|User JWT and RLS| DB[(Supabase PostgreSQL)]
  API --> Storage[Private Supabase Storage]
  API --> OCR[CPU PaddleOCR subprocess]
  OCR --> Cache[(PaddleX model volume)]
  API --> AI[Gemini]
```

React Router handles navigation. TanStack Query and Axios manage requests, Tailwind CSS styles the UI and qrcode.react renders links. FastAPI uses Pydantic, Supabase Python, PyMuPDF, Pillow, NumPy and PaddlePaddle. The two containers share Compose's default network. Supabase stays external.

```text
backend/       API routes, schemas, services, dependencies and tests
frontend/      React source, browser checks and Vercel routing
database/      schema inventory, migrations, setup and SQL tests
docs/          API contracts, schema notes and team guides
.github/       pull request and branch CI
compose.yaml   development services and model volume
```

## Supabase prerequisites

For an existing project, have its owner verify what has already been applied. `database/schema.sql` is an inventory. A blank project needs the existing base tables (profiles, documents, records and prescription items), Supabase Auth, owner RLS, private `medical-documents` storage and owner storage policies. See [schema notes](docs/DATABASE_SCHEMA.md). Compose never applies SQL.

Review the [migration files](database/migrations) on a disposable development project in this order. Have the project owner approve proposals and backfills before applying them.

1. `20261209_chat_history.sql`
2. `20261210_confirm_medical_document_proposal.sql` after checking the deployed confirmation RPC and [prescription RPC proposal](docs/prescription_confirmation_rejection_proposal.sql).
3. `20261215_medical_documents_display_name.sql` before `20261215_medical_documents_backfill_display_name.sql`.
4. `20261216_family_profiles_and_reference_ranges.sql`
5. `20261229_doctor_shares.sql`, followed separately by [the cleanup schedule](database/setup/doctor_shares_cron.sql) with Supabase Cron enabled.

For QR sharing, follow the [Stage 9 guide](docs/STAGE_9_DOCTOR_SHARING.md), set both sharing variables above and verify expiration and revocation with synthetic records. Use a reachable frontend origin for a phone.

## Daily commands

Run from the repository root. Use a second terminal for checks while the stack runs.

```powershell
docker compose up -d
docker compose ps
docker compose logs -f
docker compose logs backend
docker compose logs frontend
docker compose restart
docker compose down
```

Use `docker compose up --build` after a dependency or image change. Use `docker compose up -d --force-recreate` after editing env files. The model volume survives ordinary shutdown. See [Docker setup](docs/DOCKER_SETUP.md) for cache locations, resources, phone testing and troubleshooting.

## Run without Docker

Install Python 3.11 (repository version 3.11.9) and Node 22 with npm. Prepare the same env files above. Run from the repository root in PowerShell.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --port 8000
```

In a second terminal from the repository root run these commands.

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev
```

## Verify changes

```powershell
docker compose exec backend python -m pytest backend/tests -q
docker compose exec frontend npm test
docker compose exec frontend npm run typecheck
docker compose exec frontend npm run build
docker compose exec frontend npm run lint
```

For host checks use `.\.venv\Scripts\python.exe -m pytest backend/tests -q` and the same npm scripts from `frontend`. Live Supabase harnesses require separate authorization and disposable data.

If Vite waits for the API, check backend logs and port 8000. If requests fail, match the browser origin exactly in CORS and check the API prefix. For missing OCR models check outbound connectivity and free disk space.

Create a short-lived `feature/...` branch from current main and open a reviewed PR to main. See [team workflow](docs/TEAM_DEVELOPMENT.md). For hosting, deploy the API on Render and the frontend on Vercel using the [deployment guide](docs/DEPLOYMENT.md). CI runs checks only.
