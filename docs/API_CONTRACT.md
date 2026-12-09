# Chikitsa Health Intelligence API Contract (Stages 7–8)

Base prefix: `/api/v1`. JSON responses use UTF-8. Except for `GET /health`, all endpoints require a Supabase access token in `Authorization: Bearer <access_token>`. The backend validates the token with Supabase Auth and uses a per-request client carrying the same JWT for RLS and user-scoped queries.

Errors use FastAPI's JSON shape: `{"detail":"..."}`. Common responses are `401` for absent/invalid/expired tokens, `422` for invalid request parameters, and `503` for Supabase Auth, Gemini, or persistence service failures. Individual endpoints may also return `404` or `502` as listed below.

## Endpoints

### Health check

`GET /api/v1/health` — public liveness check.

Response `200`:

```json
{"status":"ok"}
```

### Verified health records / timeline

`GET /api/v1/records` — authenticated. Returns verified health records for profiles owned by the caller. Each record includes `id`, `test_name`, `value`, `unit`, `reference_range` (`min`, `max`), `status`, `verified`, record `created_at`, document `report_date`, and `source_document` (`id`, `document_type`, `file_name`, `storage_path`, `extraction_status`). Results are ordered by report date newest first; undated reports follow dated ones.

Query parameters:

| Name | Default | Constraints |
| --- | ---: | --- |
| `limit` | 50 | 1–100 |
| `offset` | 0 | 0 or greater |

Response `200`:

```json
{
  "records": [{"id":"...","test_name":"Glucose","value":90,"unit":"mg/dL","reference_range":{"min":70,"max":99},"status":"normal","verified":true,"created_at":"...","report_date":"2025-04-01","source_document":{"id":"...","document_type":"lab","file_name":"report.pdf","storage_path":"...","extraction_status":"complete"}}],
  "count": 1,
  "pagination": {"limit":50,"offset":0,"total":1,"has_more":false}
}
```

An account without profiles, documents, or verified records receives an empty list and total `0`. Errors: `401`, `422`, `502` when health records cannot be retrieved, `503` if Auth is unavailable.

### Health trends

`GET /api/v1/trends` — authenticated. Returns verified numeric readings matching the exact `test_name`, scoped through the caller's profiles and documents. Readings are chronological, oldest first. Units are grouped without converting between units.

Query parameters:

| Name | Required | Default | Constraints |
| --- | --- | ---: | --- |
| `test_name` | yes | — | 1–200 characters; must not be blank |
| `start_date` | no | — | ISO date, inclusive |
| `end_date` | no | — | ISO date, inclusive |
| `limit` | no | 50 | 1–100 |
| `offset` | no | 0 | 0 or greater |

`start_date` must not be later than `end_date` when both are supplied.

Response `200` contains `test_name`, paginated `readings`, `unit_series`, `count`, `insufficient_history`, `message`, and `pagination`. Each reading contains `test_name`, numeric `value`, `unit`, `reference_min`, `reference_max`, `status`, `report_date`, `source_document_name`, and `document_type` (null when unavailable). `unit_series` groups the page's readings by unit. `message` explains when no data or fewer than two readings are available.

Errors: `401`, `422` for invalid name/date/pagination values, `502` for retrieval failure, `503` if Auth is unavailable.

### Report comparison

`GET /api/v1/comparison` — authenticated. Compares two user-owned medical documents using verified health records.

Required query parameters `previous_document_id` and `latest_document_id` are UUIDs. The previous document must not have a later report date than the latest document; both documents must have report dates and must be distinct.

Response `200` contains `previous_document` and `latest_document` objects (`id`, `file_name`, `document_type`, `report_date`), `comparisons`, and `count`. A comparison row contains `test_name`, `kind`, `previous`, `latest`, `difference`, and `percentage_change`. Values in `previous` and `latest` include `value`, `unit`, `reference_min`, `reference_max`, and `status`.

`kind` is `matched`, `unit_mismatch`, `previous_only`, `latest_only`, or `ambiguous`. Test names and units are normalized conservatively; duplicate matches are ambiguous. No unit conversion is performed. Difference is `latest - previous`; percentage is null when the previous value is zero or either value is nonnumeric. Difference and percentage are null for mismatched units and ambiguous matches. These are numeric descriptions, not clinical assessments.

Errors: `401`, `404` when either document is absent or not owned by the caller (same response to avoid ownership disclosure), `422` for malformed/same IDs or invalid/missing chronology, `502` for retrieval failure, `503` if Auth is unavailable.

### Dashboard summary

`GET /api/v1/dashboard/summary` — authenticated. Counts documents for caller-owned profiles and aggregates verified records only.

Query parameter: `recent_limit` (default 10; 1–50).

Response `200`:

```json
{
  "total_verified_records": 12,
  "total_medical_documents": 4,
  "latest_report_date": "2025-04-01",
  "recent_verified_records": [{"id":"...","test_name":"Glucose","value":90,"unit":"mg/dL","reference_range":{"min":70,"max":99},"status":"normal","verified":true,"created_at":"...","report_date":"2025-04-01","source_document":{"id":"...","file_name":"report.pdf","document_type":"lab"}}],
  "counts_by_status": {"normal": 10, "high": 2}
}
```

Status counts omit null/blank statuses. No profile or verified record results in zero counts, `latest_report_date: null`, and an empty recent list. Errors: `401`, `422`, `502` for retrieval failure, `503` if Auth is unavailable.

### Personal Health Copilot chat

`POST /api/v1/assistant/chat` — authenticated. Request JSON:

```json
{"question":"What does my latest glucose result show?","session_id":null}
```

`question` is required, trimmed, and 1–2000 characters. `session_id` is optional UUID; if provided, it must identify a session owned by the caller. Up to 20 recent messages are used as untrusted conversational context; they are not evidence for medical facts. The answer is grounded in verified records fetched for the caller, and cited source IDs are checked against those records. New sessions need no supplied history.

Response `200`:

```json
{"answer":"...","sources":[{"record_id":"...","report_name":"report.pdf","report_date":"2025-04-01","test_name":"Glucose"}],"sufficient_information":true,"session_id":"uuid"}
```

The user and assistant messages are persisted atomically after generation succeeds. Errors: `401`, `422` for invalid body, `404` for an unknown or unowned session, `502` for history/session retrieval or creation failure, `503` when Gemini is unavailable/unconfigured or turn persistence fails.

### Chat sessions

All routes below require authentication and only expose sessions owned by the caller.

| Method and path | Behavior and response |
| --- | --- |
| `GET /api/v1/assistant/sessions` | List sessions ordered by `updated_at` newest first. `limit` default 20, range 1–100; `offset` default 0, nonnegative. Returns `sessions`, `count`, and `pagination`. |
| `GET /api/v1/assistant/sessions/{session_id}` | Read owned session and chronological messages. UUID path parameter. `limit` default 50, range 1–100; `offset` default 0, nonnegative. Returns `session`, `messages`, `count`, and `pagination`. |
| `POST /api/v1/assistant/sessions` | Create an empty session. Returns `201` with `{ "session": {"id":"...","user_id":"...","created_at":"...","updated_at":"..."} }`. |
| `DELETE /api/v1/assistant/sessions/{session_id}` | Delete an owned session and cascade its messages. Returns `204` with no body. |

Session read/delete errors include `401`, `404` for missing/unowned sessions, `422` for invalid UUID/pagination, `502` for database retrieval/deletion failure, and `503` for unavailable Auth. Session creation may return `502`.
