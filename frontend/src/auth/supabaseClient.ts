import { createClient, type SupabaseClient } from '@supabase/supabase-js';

const rawSupabaseUrl = import.meta.env.VITE_SUPABASE_URL?.trim() ?? '';
const rawSupabaseAnonKey = import.meta.env.VITE_SUPABASE_ANON_KEY?.trim() ?? '';

function isValidHttpUrl(value: string): boolean {
  try {
    const parsed = new URL(value);
    return parsed.protocol === 'https:' || parsed.protocol === 'http:';
  } catch {
    return false;
  }
}

function getConfigurationIssue(): string | null {
  if (!rawSupabaseUrl || !rawSupabaseAnonKey) {
    return 'Supabase environment variables VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY are not configured.';
  }
  if (
    rawSupabaseUrl.includes('your-project-ref') ||
    rawSupabaseAnonKey.includes('your-supabase-anon-key')
  ) {
    return 'Replace the placeholder values for VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY in frontend/.env.';
  }
  if (!isValidHttpUrl(rawSupabaseUrl)) {
    return 'VITE_SUPABASE_URL must be a valid http or https URL.';
  }
  return null;
}

export const supabaseConfigError: string | null = getConfigurationIssue();
export const isSupabaseConfigured: boolean = supabaseConfigError === null;

/**
 * Single reusable Supabase browser client initialized strictly from public
 * Vite environment variables (never service-role keys or hardcoded credentials).
 */
export const supabase: SupabaseClient | null =
  rawSupabaseUrl && rawSupabaseAnonKey && isValidHttpUrl(rawSupabaseUrl)
    ? createClient(rawSupabaseUrl, rawSupabaseAnonKey, {
        auth: {
          autoRefreshToken: true,
          detectSessionInUrl: true,
        },
      })
    : null;
