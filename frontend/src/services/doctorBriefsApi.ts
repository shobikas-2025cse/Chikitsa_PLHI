import { ApiError, requestJson } from './api';
import { publicEnv } from './env';
import { getSupabaseClient } from './supabase';
import type { DoctorBrief, DoctorBriefDashboard } from '../types/doctorBriefs';

export const doctorBriefsApi = {
  getDashboard() {
    return requestJson<DoctorBriefDashboard>('/api/doctor-briefs/dashboard');
  },
  generateBrief(profileId?: string | null) {
    return requestJson<DoctorBrief>('/api/doctor-briefs/generate', {
      method: 'POST',
      body: JSON.stringify(profileId ? { profile_id: profileId } : {}),
    });
  },
  getBrief(briefId: string) {
    return requestJson<DoctorBrief>(`/api/doctor-briefs/${briefId}`);
  },
  approveBrief(briefId: string, notes: string) {
    return requestJson<DoctorBrief>(`/api/doctor-briefs/${briefId}/approve`, {
      method: 'POST',
      body: JSON.stringify({
        patient_consultation_notes: notes.trim() ? notes.trim() : null,
      }),
    });
  },
  async downloadPdf(briefId: string): Promise<Blob> {
    const client = getSupabaseClient();
    const token = client ? (await client.auth.getSession()).data.session?.access_token : null;
    const headers = new Headers();
    if (token) headers.set('Authorization', `Bearer ${token}`);
    const resp = await fetch(`${publicEnv.apiBaseUrl}/api/doctor-briefs/${briefId}/export`, {
      method: 'GET',
      headers,
    });
    if (!resp.ok) {
      let detail = 'Unable to export Doctor Brief PDF.';
      try {
        const body = (await resp.json()) as { detail?: string };
        if (body.detail) detail = body.detail;
      } catch {
        // Keep safe fallback
      }
      throw new ApiError(resp.status, detail);
    }
    return resp.blob();
  },
};
