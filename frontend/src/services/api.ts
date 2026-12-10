import { publicEnv } from './env';
import { getSupabaseClient } from './supabase';

export interface ConsentPayload {
  consent_type: 'signup' | 'document_upload' | 'ai_processing' | 'caregiver_share';
  consent_version: string;
  privacy_policy_version: string;
  terms_version: string;
  granted: boolean;
  purpose: string;
  ai_provider_disclosed: boolean;
}

export interface LocalAuthSession {
  access_token: string;
  user_id: string;
  email: string;
}

export interface DocumentItem {
  id: string;
  document_type: string;
  original_filename_sanitized: string;
  mime_type: string;
  byte_size: number;
  extraction_status: string;
  uploaded_at: string;
}

export interface ReminderItem {
  id: string;
  title: string;
  schedule_type: string;
  due_at: string;
  status: string;
}

export interface TimelineItem {
  id: string;
  event_type: string;
  title: string;
  event_date: string | null;
  summary_text: string | null;
  verified_by_user: boolean;
}

const LOCAL_SESSION_STORAGE_KEY = 'chikitsa_local_session_v1';

export function getStoredLocalSession(): LocalAuthSession | null {
  try {
    if (typeof window === 'undefined' || !window.sessionStorage) return null;
    const raw = window.sessionStorage.getItem(LOCAL_SESSION_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<LocalAuthSession>;
    if (parsed.access_token && parsed.user_id && parsed.email) {
      return parsed as LocalAuthSession;
    }
    return null;
  } catch {
    return null;
  }
}

export function setStoredLocalSession(session: LocalAuthSession | null): void {
  try {
    if (typeof window === 'undefined' || !window.sessionStorage) return;
    if (!session) {
      window.sessionStorage.removeItem(LOCAL_SESSION_STORAGE_KEY);
    } else {
      window.sessionStorage.setItem(LOCAL_SESSION_STORAGE_KEY, JSON.stringify(session));
    }
  } catch {
    // Ignore restricted storage environments (e.g. headless tests)
  }
}

export class ApiError extends Error {
  readonly status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function getAccessToken(): Promise<string | null> {
  const client = getSupabaseClient();
  if (client) {
    const { data } = await client.auth.getSession();
    if (data.session?.access_token) {
      return data.session.access_token;
    }
  }
  return getStoredLocalSession()?.access_token ?? null;
}

export async function requestJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = await getAccessToken();
  const headers = new Headers(init.headers || {});
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  if (!(init.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), 30000);
  try {
    const resp = await fetch(`${publicEnv.apiBaseUrl}${path}`, {
      ...init,
      headers,
      signal: controller.signal,
    });
    if (!resp.ok) {
      let detail = 'Request failed. Please try again.';
      try {
        const body = (await resp.json()) as { detail?: string };
        if (body.detail) detail = body.detail;
      } catch {
        // Keep safe fallback message
      }
      throw new ApiError(resp.status, detail);
    }
    return (await resp.json()) as T;
  } finally {
    window.clearTimeout(timer);
  }
}

export const chikitsaApi = {
  getAuthMode() {
    return requestJson<{ mode: 'local_dev' | 'supabase'; supabase_configured: boolean }>(
      '/api/v1/auth/mode',
    );
  },
  async startLocalSession(email = 'patient@chikitsa.local') {
    const session = await requestJson<LocalAuthSession & { token_type: string; expires_in: number }>(
      '/api/v1/auth/local-session',
      {
        method: 'POST',
        body: JSON.stringify({ email }),
      },
    );
    const clean: LocalAuthSession = {
      access_token: session.access_token,
      user_id: session.user_id,
      email: session.email,
    };
    setStoredLocalSession(clean);
    return clean;
  },
  recordConsent(payload: ConsentPayload) {
    return requestJson('/api/v1/privacy/consent', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },
  listConsents() {
    return requestJson<Array<{ consent_type: string; granted: boolean; withdrawn_at: string | null }>>(
      '/api/v1/privacy/consent',
    );
  },
  withdrawConsent(consentType: ConsentPayload['consent_type']) {
    return requestJson('/api/v1/privacy/withdraw-consent', {
      method: 'POST',
      body: JSON.stringify({ consent_type: consentType }),
    });
  },
  exportData() {
    return requestJson<Record<string, unknown>>('/api/v1/privacy/export');
  },
  deleteAccount() {
    return requestJson<{ deleted: boolean; storage_objects_removed: number }>('/api/v1/privacy/account', {
      method: 'DELETE',
      body: JSON.stringify({ confirm_phrase: 'DELETE MY ACCOUNT' }),
    });
  },
  uploadDocument(file: File, documentType: string) {
    const form = new FormData();
    form.append('file', file);
    form.append('document_type', documentType);
    return requestJson<{ document: DocumentItem; job_id: string; message: string }>(
      '/api/v1/documents/upload',
      { method: 'POST', body: form },
    );
  },
  listDocuments() {
    return requestJson<{ items: DocumentItem[]; total: number }>('/api/v1/documents?limit=25');
  },
  getJobStatus(jobId: string) {
    return requestJson<{ id: string; status: string; error_message?: string }>(`/api/v1/jobs/${jobId}`);
  },
  listTimeline() {
    return requestJson<{ items: TimelineItem[]; total: number }>('/api/v1/timeline?limit=25');
  },
  listReminders() {
    return requestJson<{ items: ReminderItem[]; total: number }>('/api/v1/reminders?limit=50');
  },
  createReminder(payload: {
    title: string;
    schedule_type: 'daily' | 'weekly' | 'follow_up' | 'custom';
    due_at: string;
  }) {
    return requestJson<ReminderItem>('/api/v1/reminders', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },
};
