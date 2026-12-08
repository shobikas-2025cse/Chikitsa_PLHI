# Privacy & Legal Readiness Checklist (India — DPDP Act 2023)

> [!IMPORTANT]
> This checklist describes **what is technically implemented** in the repository versus **what requires human/legal action** before commercial launch. Nothing here constitutes legal advice, and the app must **not** be advertised as "DPDP certified" or "HIPAA compliant".

## 1. Technically Implemented in Codebase
- **Versioned Consent Gate & Persistence:**
  - `ConsentGateModal` ([ConsentGateModal.tsx](file:///c:/Users/vanth/OneDrive/Documents/PLHIA/Chikitsa_PLHI/frontend/src/components/ConsentGateModal.tsx)) explains what data is collected, purpose, India storage/retention, and backend Gemini AI processing before upload.
  - `consent_records` table ([0001_initial_schema.up.sql](file:///c:/Users/vanth/OneDrive/Documents/PLHIA/Chikitsa_PLHI/database/migrations/0001_initial_schema.up.sql)) and `/api/v1/privacy/consent` ([privacy.py](file:///c:/Users/vanth/OneDrive/Documents/PLHIA/Chikitsa_PLHI/backend/routes/privacy.py)) store `consent_version`, `privacy_policy_version`, `terms_version`, `ai_provider_disclosed`, and `withdrawn_at`.
  - `/api/v1/documents/upload` blocks uploads with `403` unless active `document_upload` and `ai_processing` consents exist.
- **Draft Legal Pages & Persistent Medical Disclaimer:**
  - [PrivacyPolicyPage.tsx](file:///c:/Users/vanth/OneDrive/Documents/PLHIA/Chikitsa_PLHI/frontend/src/pages/PrivacyPolicyPage.tsx) and [TermsOfUsePage.tsx](file:///c:/Users/vanth/OneDrive/Documents/PLHIA/Chikitsa_PLHI/frontend/src/pages/TermsOfUsePage.tsx) with explicit `[PLACEHOLDER — LEGAL REVIEW REQUIRED]` alerts.
  - [MedicalDisclaimerBanner.tsx](file:///c:/Users/vanth/OneDrive/Documents/PLHIA/Chikitsa_PLHI/frontend/src/components/MedicalDisclaimerBanner.tsx) displayed persistently across the UI and returned on public doctor share summaries.
- **Data Subject Rights:**
  - Export My Data: `GET /api/v1/privacy/export`
  - Withdraw Consent: `POST /api/v1/privacy/withdraw-consent`
  - Delete Account & All Data: `DELETE /api/v1/privacy/account` (deletes private storage objects + cascades database rows + deletes Supabase auth user).
- **Data Minimization & India Residency Targets:**
  - Non-PHI `audit_logs` and scrubbed structured logging (`backend/logging_config.py`).
  - Deployment configs pinned to `asia-south1` (Cloud Run Mumbai) and `ap-south-1` (Supabase Mumbai).
- **Gemini Paid-Tier Guard:**
  - `GEMINI_PAID_TIER_CONFIRMED` flag surfaced on `/health` and documented in `.env.example` (defaults to `false` until human confirms billing tier).

## 2. Requires Human & Qualified Legal Counsel Action
1. **Finalize Privacy Policy & Terms of Use:** Replace all `[PLACEHOLDER]` sections with lawyer-approved text, including registered Data Fiduciary entity details and Grievance Officer contact/SLA.
2. **Gemini Paid API Tier Verification:** Confirm the GCP / Google AI Studio billing account used for `GEMINI_API_KEY` is on a **Paid Tier** (or Vertex AI in `asia-south1` under Google Cloud Data Processing Addendum) where prompts/files are **not** used to train Google models, then set `GEMINI_PAID_TIER_CONFIRMED=true`.
3. **Open Legal Decision — Minors (<18 years):** Under DPDP Act 2023 Section 9, processing children's personal data requires verifiable parental/guardian consent and prohibits tracking/behavioral monitoring. Decide whether to restrict accounts to 18+ adults and how to verify guardian consent for minor family sub-profiles.
4. **Open Legal Decision — Nominee / Caregiver Sharing:** Under DPDP Act 2023 Section 14, individuals may nominate another person to exercise rights in the event of death or incapacity. Define the product workflow and identity verification process with counsel.
5. **Retention Schedule Sign-off:** Confirm whether default `retention_days` (`1825` days / 5 years) meets clinical expectations and DPDP storage limitation rules.
