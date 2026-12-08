# Chikitsa Production Operations Runbook

## 1. Instant Rollback (Cloud Run & Firebase Hosting)

### Backend (Google Cloud Run — `asia-south1`)
1. List recent revisions:
   ```bash
   gcloud run revisions list --service chikitsa-api-prod --region asia-south1
   ```
2. Route 100% of traffic back to the last known healthy revision:
   ```bash
   gcloud run services update-traffic chikitsa-api-prod \
     --region asia-south1 \
     --to-revisions <PREVIOUS_HEALTHY_REVISION>=100
   ```
3. Verify `/health` and `/ready` return HTTP 200.

### Frontend (Firebase Hosting)
1. Open Firebase Console -> Hosting -> Release History (or run `firebase hosting:clone` from the previous release version) and roll back to the prior release.

---

## 2. Secret & Key Rotation

1. **Gemini API Key:** Generate a new key in Google AI Studio / GCP (paid-tier project), add a new version in GCP Secret Manager (`gcloud secrets versions add GEMINI_API_KEY --data-file=-`), deploy or restart Cloud Run so `:latest` picks it up, verify `/api/v1/documents/upload`, then revoke the old key.
2. **Supabase Service Role Key / JWT Secret:** Rotate in Supabase Dashboard -> Project Settings -> API (only during planned maintenance if rotating JWT secret, as active user JWTs will be invalidated), update GCP Secret Manager versions for `SUPABASE_SERVICE_ROLE_KEY` and `SUPABASE_JWT_SECRET`, and redeploy Cloud Run.
3. **Never** commit keys to git or print secret values in CI logs.

---

## 3. Outage Response Checklist

1. Check `/health` (process alive) and `/ready` (Supabase Postgres connectivity).
2. Check GCP Cloud Logging for `503 service_unavailable` or `AI_TIMEOUT_OR_UNAVAILABLE` error spikes (no PHI is logged).
3. If Gemini API is degraded:
   - Uploads safely queue and mark jobs `failed` with a friendly retry message; stored documents remain intact.
   - Verify no partial/unverified extractions are entering timelines or alerts.
4. If Supabase is degraded:
   - Confirm status on `status.supabase.com`; Cloud Run `/ready` returns 503 for uptime alerting.

---

## 4. Suspected Data Breach Response & Notification Checklist (India)

1. **Contain (0–1 hour):**
   - Revoke compromised credentials (`SUPABASE_SERVICE_ROLE_KEY`, `GEMINI_API_KEY`, OAuth/JWT secrets) and force-invalidate active sessions if auth tokens are suspected.
   - Temporarily set `ALLOWED_ORIGINS` or pause public routes if active exploitation is ongoing.
   - Preserve Cloud Logging, Supabase Postgres logs, and `audit_logs` records (without copying PHI to unencrypted channels).
2. **Assess Scope (1–6 hours):**
   - Identify affected `user_id`s, record types, and whether private storage objects (`health-documents`) or database rows were accessed.
3. **Regulatory & User Notification (Legal Counsel Required):**
   - **CERT-In Directions (2022):** Certain cyber security incidents must be reported to CERT-In within **6 hours** of noticing/being brought to notice.
   - **India DPDP Act 2023 (Section 8(6)):** Notify the **Data Protection Board of India** and **each affected Data Principal** in the prescribed form and manner upon becoming aware of any personal data breach.
   - Engage legal counsel before external communications and document all containment steps.
