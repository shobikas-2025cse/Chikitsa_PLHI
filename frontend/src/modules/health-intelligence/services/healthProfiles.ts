import { supabase } from '../../../auth/supabaseClient';
import { apiClient } from '../../../services/apiClient';
import type {
  FamilyProfile,
  FamilyProfileListResponse,
  FamilyRelationship,
  PregnancyStatus,
  SexCategory,
} from '../types/health.types';

export interface HealthProfileOption {
  id: string;
  full_name: string;
  relationship?: string;
  date_of_birth?: string | null;
  age_years?: number | null;
  sex_category?: SexCategory | null;
  pregnancy_status?: PregnancyStatus | null;
  photo_url?: string | null;
  clinical_notes?: string | null;
  is_archived?: boolean;
  schema_extended?: boolean;
}

export interface FamilyProfileInput {
  full_name: string;
  relationship: FamilyRelationship;
  date_of_birth?: string | null;
  sex_category?: SexCategory | null;
  pregnancy_status?: PregnancyStatus | null;
  photo_url?: string | null;
  clinical_notes?: string | null;
}

function requireSupabase() {
  if (!supabase) throw new Error('Profile service is not configured.');
  return supabase;
}

export async function listFamilyProfiles(
  includeArchived = false
): Promise<FamilyProfileListResponse> {
  const { data } = await apiClient.get<FamilyProfileListResponse>('/profiles', {
    params: { include_archived: includeArchived },
  });
  return data;
}

export async function createFamilyProfile(
  payload: FamilyProfileInput
): Promise<FamilyProfile> {
  const { data } = await apiClient.post<{ profile: FamilyProfile }>(
    '/profiles',
    {
      full_name: payload.full_name.trim(),
      relationship: payload.relationship,
      date_of_birth: payload.date_of_birth || null,
      sex_category: payload.sex_category || null,
      pregnancy_status: payload.pregnancy_status || null,
      photo_url: payload.photo_url || null,
      clinical_notes: payload.clinical_notes?.trim() || null,
    }
  );
  return data.profile;
}

export async function updateFamilyProfile(
  profileId: string,
  payload: Partial<FamilyProfileInput> & { is_archived?: boolean }
): Promise<FamilyProfile> {
  const { data } = await apiClient.patch<{ profile: FamilyProfile }>(
    `/profiles/${encodeURIComponent(profileId)}`,
    payload
  );
  return data.profile;
}

export async function archiveFamilyProfile(
  profileId: string
): Promise<FamilyProfile> {
  const { data } = await apiClient.post<{ profile: FamilyProfile }>(
    `/profiles/${encodeURIComponent(profileId)}/archive`
  );
  return data.profile;
}

export async function restoreFamilyProfile(
  profileId: string
): Promise<FamilyProfile> {
  const { data } = await apiClient.post<{ profile: FamilyProfile }>(
    `/profiles/${encodeURIComponent(profileId)}/restore`
  );
  return data.profile;
}

export async function listOwnedHealthProfiles(
  userId: string
): Promise<HealthProfileOption[]> {
  try {
    const res = await listFamilyProfiles(false);
    return res.profiles;
  } catch {
    const client = requireSupabase();
    const { data, error } = await client
      .from('health_profiles')
      .select('id, full_name')
      .eq('user_id', userId)
      .order('created_at', { ascending: true });
    if (error) {
      throw new Error(
        'Could not load your health profiles. Check your connection and try again.'
      );
    }
    return (data ?? []) as HealthProfileOption[];
  }
}

export async function createOwnedHealthProfile(
  userId: string,
  fullName: string
): Promise<HealthProfileOption> {
  const name = fullName.trim();
  if (!name) {
    throw new Error('Add your name to your account before creating a health profile.');
  }
  try {
    return await createFamilyProfile({ full_name: name, relationship: 'self' });
  } catch {
    const client = requireSupabase();
    const { data: authData, error: authError } = await client.auth.getUser();
    if (authError || authData.user?.id !== userId) {
      throw new Error(
        'Your sign-in session changed. Sign in again before creating a profile.'
      );
    }
    const { data, error } = await client
      .from('health_profiles')
      .insert({ user_id: userId, full_name: name })
      .select('id, full_name')
      .single();
    if (error || !data) {
      throw new Error(
        'Could not create your health profile. Check your access and try again.'
      );
    }
    return { id: data.id, full_name: data.full_name };
  }
}
