# Chikitsa API Contract (v1)

All `/api/v1/*` endpoints (except `/api/v1/shares/public/{raw_token}`) require `Authorization: Bearer <supabase_jwt>`. User identity is derived strictly from the verified JWT `sub` claim.

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| `GET` | `/health` | Public | Liveness probe & Gemini paid-tier flag |
| `GET` | `/ready` | Public | Readiness probe verifying Supabase connectivity |
| `POST` | `/api/v1/privacy/consent` | JWT | Record versioned DPDP consent |
| `GET` | `/api/v1/privacy/consent` | JWT | List user consent history |
| `POST` | `/api/v1/privacy/withdraw-consent` | JWT | Withdraw consent category |
| `GET` | `/api/v1/privacy/export` | JWT | Export all user records (JSON) |
| `DELETE` | `/api/v1/privacy/account` | JWT | Delete storage files, DB rows, and auth user |
| `POST` | `/api/v1/documents/upload` | JWT + Consent | Validate JPEG/PNG/PDF, store privately, queue Gemini job (`202`) |
| `GET` | `/api/v1/documents` | JWT | Paginated list of user's documents |
| `GET` | `/api/v1/documents/{id}/signed-url` | JWT | Short-lived (120s) signed storage URL |
| `GET` | `/api/v1/jobs/{job_id}` | JWT | Poll background extraction job status |
| `GET` | `/api/v1/extractions/{id}` | JWT | Fetch unverified/verified AI extraction |
| `POST` | `/api/v1/extractions/{id}/verify` | JWT | Confirm or reject extraction; runs deterministic rules only on `verify` |
| `GET` | `/api/v1/timeline` | JWT | Paginated longitudinal timeline (`verified_only=true` default) |
| `POST` | `/api/v1/reminders` | JWT | Create reminder (rejects unverified extraction links) |
| `GET` | `/api/v1/reminders` | JWT | Paginated list of reminders |
| `GET` | `/api/v1/alerts` | JWT | Paginated deterministic alerts |
| `POST` | `/api/v1/alerts/{id}/acknowledge` | JWT | Acknowledge alert |
| `POST` | `/api/v1/shares` | JWT | Create time-bounded share link over verified events only |
| `GET` | `/api/v1/shares` | JWT | Paginated list of share links |
| `POST` | `/api/v1/shares/{id}/revoke` | JWT | Immediately revoke share link |
| `GET` | `/api/v1/shares/public/{raw_token}` | Token | Read-only doctor summary + medical disclaimer |
| `GET` | `/api/symptoms/medications` | JWT | List user's confirmed medications for symptom linking |
| `GET` | `/api/symptoms/summary` | JWT | Total, 30-day, top 5 symptoms, severity counts, and 5 recent entries |
| `GET` | `/api/symptoms/trends` | JWT | SQL-aggregated continuous timezone buckets (`day\|week\|month`) |
| `POST` | `/api/symptoms/organise` | JWT | Optional Gemini draft structuring (`SYMPTOMS_AI_ORGANISE_ENABLED`); saves nothing |
| `POST` | `/api/symptoms` | JWT | Create symptom or user-reported possible side-effect log |
| `GET` | `/api/symptoms` | JWT | Paginated, filtered symptom history (`limit`, `offset`, `q`, `severity`, `entry_type`, `medication_id`, `from`, `to`, `profile_id`) |
| `GET` | `/api/symptoms/{id}` | JWT | Fetch single symptom entry owned by caller |
| `PUT` | `/api/symptoms/{id}` | JWT | Update symptom entry owned by caller |
| `DELETE` | `/api/symptoms/{id}` | JWT | Delete symptom entry owned by caller |
