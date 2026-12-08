/**
 * Public frontend environment configuration.
 * Only VITE_* public keys (Supabase URL, Supabase anon key, API URL, Sentry DSN) are allowed here.
 * NEVER reference GEMINI_API_KEY or SUPABASE_SERVICE_ROLE_KEY in frontend code.
 */
export const publicEnv = {
  appEnv: import.meta.env.VITE_APP_ENV || 'development',
  apiBaseUrl: (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8080').replace(/\/+$/, ''),
  supabaseUrl: import.meta.env.VITE_SUPABASE_URL || '',
  supabaseAnonKey: import.meta.env.VITE_SUPABASE_ANON_KEY || '',
  sentryDsn: import.meta.env.VITE_SENTRY_DSN || '',
  consentVersion: import.meta.env.VITE_CONSENT_VERSION || '2026-12-01-v1',
  privacyPolicyVersion: import.meta.env.VITE_PRIVACY_POLICY_VERSION || '2026-12-01-v1',
  termsVersion: import.meta.env.VITE_TERMS_VERSION || '2026-12-01-v1',
} as const;
