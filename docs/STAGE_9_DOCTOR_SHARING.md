# Stage 9 · Doctor sharing

## Enable sharing

1. Start with a staging Supabase project and synthetic records. The repository's database/schema.sql is a schema inventory. Confirm the project has health_profiles (including is_archived and clinical_notes), medical_documents (including display_name), health_records, prescription_items with verified flags, the private medical-documents bucket and the existing owner RLS and storage policies. Check the family, naming and confirmation migrations before proceeding.
2. Review [20261229_doctor_shares.sql](../database/migrations/20261229_doctor_shares.sql). Run the whole transaction in Supabase SQL Editor as the project database owner on PostgreSQL 14 or newer. The same script supports a fresh installation, an upgrade from the original Stage 9 schema and repeat runs. If another version of the table exists, compare its columns, keys and constraints first. Roll back and reconcile incompatible schemas before retrying. No existing health table or RLS policy is replaced. The API does not migrate automatically.
3. Enable [Supabase Cron](https://supabase.com/docs/guides/cron/quickstart) in the project, then run [doctor_shares_cron.sql](../database/setup/doctor_shares_cron.sql) separately as the same database owner. It checks pg_cron availability and installation, schedules the named job every five minutes and verifies its configuration. Rerun with the same role to update the named job. An unavailable extension produces a warning and leaves scheduling pending. In that case use a private scheduler to run `select public.cleanup_doctor_shares();` every five minutes. With Cron enabled, check actual execution after at least one five-minute interval.

   ```sql
   select j.jobid, j.active, j.schedule, r.start_time, r.status
   from cron.job j left join cron.job_run_details r on j.jobid = r.jobid
   where j.jobname = 'chikitsa-share-cleanup' and j.username = current_user
   order by r.start_time desc limit 5;
   ```

   The migration runs cleanup once. Expiration checks work independently of the scheduler. Cleanup removes expired and revoked snapshots and private file references while retaining session metadata including names, permissions and visit counts. Include that metadata in your retention policy.

   Archiving or changing profile ownership revokes all existing sessions in the same transaction and clears their medical payloads. Restoring a profile requires a new link. The upgrade also revokes sessions for currently archived profiles, owner mismatches and invalid active snapshots. An archive followed by restoration before this trigger was installed cannot be inferred from the current profile flag. Revoke any such historical links in Manage Shared Access.
4. Set **DOCTOR_SHARE_SERVICE_ROLE_KEY** in backend/.env locally or Render's secret settings. Use the service role key from the same project as SUPABASE_URL. It has broad privileges. Never include it in Vite, client code or logs. Keep SUPABASE_ANON_KEY for normal owner reads. Set APP_ENVIRONMENT=production on Render and CORS_ALLOWED_ORIGINS to exact HTTPS frontend origins. Configure trusted proxy handling so FastAPI sees HTTPS and the real client address only from the trusted ingress. Disable request and response body logging and session replay.
5. Set **VITE_PUBLIC_FRONTEND_URL** to the canonical HTTPS origin of the frontend, without a path. It defaults to the current origin. Set VITE_API_BASE_URL to the reachable HTTPS backend URL including /api/v1. Keep the existing public Supabase URL and anon key. Run npm ci in frontend and rebuild Vercel. Keep frontend/vercel.json's SPA rewrite. Check /doctor-share directly in a signed-out browser. A missing token should show the denied page.
6. Validate access and revocation on staging before deploying to real users. The API limit is 90 validation requests per client IP per minute per worker. Add a shared ingress rate limit for multiple workers or instances. Do not log fragments, bodies, credentials or medical content.

## Using a phone locally

Use a private network and synthetic accounts only. A reachable HTTPS staging deployment is preferable. For a development-only LAN test, replace 192.168.1.20 with the computer's actual LAN IPv4 address. Set APP_ENVIRONMENT=development and CORS_ALLOWED_ORIGINS=http://192.168.1.20:5173 in backend/.env. Set VITE_PUBLIC_FRONTEND_URL=http://192.168.1.20:5173 and VITE_API_BASE_URL=http://192.168.1.20:8000/api/v1 in frontend/.env. Restart both processes.

```powershell
# From Chikitsa_PLHI
backend/.venv/Scripts/python.exe -m uvicorn backend.main:app --host 192.168.1.20 --port 8000
# In a second terminal from the same directory
Set-Location frontend
npm.cmd run dev -- --host 192.168.1.20 --port 5173 --strictPort
```

Allow these ports only on the trusted private network for the test. Open the LAN frontend address on the computer. Sign in, upload and confirm synthetic reports on two profiles. Leave the first active. On the second card choose **Share with Doctor**, check the name and relationship, select a subset, authorize and generate. Scan using a separate phone on the same Wi-Fi. Confirm the phone shows only the chosen patient's selected sections, no login prompt and no token in the address bar. Verify one selected original opens. Add another report and confirm the existing link still shows the old snapshot.

Close the modal and open **Family Health Profiles → Manage Shared Access**. Revoke the session. A new scan should fail immediately. An open view should clear on focus or at the next 15-second check. Repeat with a 15-minute link and let it expire. HTTP on a LAN can expose data and may disable the clipboard API. Use manual copy if prompted. Restore local settings after testing.

## Scope and safeguards

- The family card supplies its own profile. The dashboard supplies the active profile from ActiveProfileContext. The standalone entry in main.tsx strips the fragment before loading the doctor page. It bypasses the patient router, Supabase Auth, query cache and sidebar. A refresh needs a fresh scan of the original link.
- The authenticated backend validates ownership through HealthProfileService and the user's RLS client. The database checks profile ownership on insert. Server-only operations store a SHA-256 digest of a random 32-byte token, check time and revocation, and count resolutions atomically. Status checks and previews do not count visits. Browser roles have no direct access to the session table or RPCs.
- Any bearer can view the selected information. Visits do not establish a visitor's identity. Closing the modal discards its token without revoking it. Revoke and regenerate if lost. Future access can be stopped. Already copied or captured information cannot be recalled.
- Basic information uses stored name, age and sex. Medical history means the patient's profile notes. Review free text and original files for identifying information before sharing. History, timeline, comparisons and trends are independent permissions. The timeline includes dated verified report events. Trends and comparisons use ReportComparisonService across eligible dated labs and require repeated parameters. Lab statuses use stored numeric bounds where available. Missing fields stay blank or omitted. Prescriptions are historical. No inferred active medicines, family history, allergies or symptom notes are added.
- Up to 20 explicitly selected, confirmed originals with verified items and canonical owner/document storage paths are supported. Generation reads them to pin their hashes. Changed or missing originals cannot be previewed. Each preview checks the selected ID and token, downloads privately, verifies the bytes and rechecks access. PDF display depends on browser PDF support. Large selections may take longer.
- Sharing responses use no-store and no-referrer. The frontend renders qrcode.react locally. No third-party QR or tracking services are needed.

## Routes under /api/v1/doctor-shares

| Method | Suffix | Access and response |
| --- | --- | --- |
| GET | /options/{profile_id} | Owner, available categories and eligible files |
| POST | base | Owner, profile_id, permissions, document_ids, duration (15/30/60/120 minutes), authorized=true. Returns one-time token and timing |
| GET | base | Owner, metadata for management |
| POST | /{share_id}/revoke | Owner, invalidate and clear data |
| POST | /resolve | Token in JSON body, selected snapshot and timing |
| POST | /status | Token in JSON body, timing only |
| POST | /preview | Token and document_id in JSON body, file bytes |

## Verification

Run backend/.venv/Scripts/python.exe -m pytest backend/tests -q from the project root. In frontend run npm test, npm run typecheck and npm run build. The browser and database integration tests use separate temporary Node tools and installed Chrome. Run these from the project root in PowerShell.

```powershell
npm.cmd install --prefix "$env:TEMP/chikitsa-stage9-tests" playwright-core jsqr pngjs @electric-sql/pglite --ignore-scripts --no-audit --no-fund
$env:NODE_PATH="$env:TEMP/chikitsa-stage9-tests/node_modules"
node database/tests/doctor_shares.cjs
# In a second terminal, start the synthetic frontend
Set-Location frontend
$env:VITE_PUBLIC_FRONTEND_URL='http://127.0.0.1:5199'
$env:VITE_API_BASE_URL='http://127.0.0.1:8199/api/v1'
$env:VITE_SUPABASE_URL='https://synthetic.supabase.co'
$env:VITE_SUPABASE_ANON_KEY='synthetic'
npm.cmd run dev -- --host 127.0.0.1 --port 5199 --strictPort
# Back in the first terminal
node frontend/tests/doctorShare.browser.cjs
```

The browser test intercepts API calls and decodes the rendered QR at mobile width. Backend tests use synthetic Supabase doubles. PGlite executes the migration and exercises permissions, ownership, duration, resolution, counting, cleanup and expiry in disposable PostgreSQL. These checks do not validate hosted PostgREST, real Storage, production proxy settings or physical cameras.

## File inventory

New files

- backend/routes/doctor_shares.py, backend/schemas/doctor_shares.py, backend/services/doctor_share_service.py, backend/tests/test_doctor_shares.py
- database/migrations/20261229_doctor_shares.sql, database/setup/doctor_shares_cron.sql, database/tests/doctor_shares.cjs
- frontend/src/sharing/ShareButton.tsx, DoctorView.tsx and shared.ts
- frontend/tests/doctorShare.test.mjs and doctorShare.browser.cjs
- docs/STAGE_9_DOCTOR_SHARING.md

Modified files

- backend/.env.example, backend/config.py and backend/api_router.py
- frontend/.env.example, frontend/index.html, frontend/package.json, frontend/package-lock.json and frontend/src/main.tsx
- frontend/src/modules/health-intelligence/pages/FamilyProfilesPage.tsx and HealthDashboardPage.tsx

The pre-existing backend/dependencies/auth.py, backend/tests/test_auth_retry.py and frontend/vercel.json changes are preserved.
