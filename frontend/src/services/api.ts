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

export class ApiError extends Error {
  readonly status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function getAccessToken(): Promise<string | null> {
  const client = getSupabaseClient();
  if (!client) return null;
  const { data } = await client.auth.getSession();
  return data.session?.access_token ?? null;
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
  recordConsent(payload: ConsentPayload) {
    return requestJson('/api/v1/privacy/consent', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },
  listConsents() {
    return requestJson<Array<Record<string, unknown>>>('/api/v1/privacy/consent');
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
    return requestJson<{ document: { id: string }; job_id: string; message: string }>(
      '/api/v1/documents/upload',
      { method: 'POST', body: form },
    );
  },
  getJobStatus(jobId: string) {
    return requestJson<{ id: string; status: string; error_message?: string }>(`/api/v1/jobs/${jobId}`);
  },
  listTimeline() {
    return requestJson<{ items: Array<Record<string, unknown>>; total: number }>('/api/v1/timeline');
  },
};
