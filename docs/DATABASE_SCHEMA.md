# Chikitsa Database Schema & RLS Overview

See versioned migrations in [database/migrations/](file:///c:/Users/vanth/OneDrive/Documents/PLHIA/Chikitsa_PLHI/database/migrations/0001_initial_schema.up.sql).

- **Tables (12 total, all with `ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY`):**
  1. `profiles` (`auth.uid() = id`)
  2. `family_members` (`auth.uid() = owner_user_id`)
  3. `consent_records` (`auth.uid() = user_id`)
  4. `documents` (`auth.uid() = owner_user_id`)
  5. `extractions` (`auth.uid() = owner_user_id`, defaults `verification_status='unverified'`)
  6. `timeline_events` (`auth.uid() = owner_user_id`)
  7. `reminders` (`auth.uid() = owner_user_id`, DB trigger blocks unverified `source_extraction_id`)
  8. `alerts` (`auth.uid() = owner_user_id`, DB trigger blocks unverified `timeline_event_id`)
  9. `share_links` (`auth.uid() = owner_user_id`, stores SHA-256 `token_hash` only)
  10. `background_jobs` (`auth.uid() = owner_user_id`)
  11. `user_ai_quotas` (`auth.uid() = user_id`)
  12. `audit_logs` (`auth.uid() = user_id` SELECT only; no PHI stored)
  13. `symptom_logs` (`auth.uid() = user_id`; `related_medication_id` -> `timeline_events(id)` confirmed medications; `profile_id` -> `family_members(id)`; `get_symptom_summary` & `get_symptom_trends` `SECURITY INVOKER` RPCs)
- **Private Storage Bucket:** `health-documents` (`public = false`, 10 MB max, MIME restricted to `image/jpeg`, `image/png`, `application/pdf`, RLS prefix `<auth.uid()>/`).
