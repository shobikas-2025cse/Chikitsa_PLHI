import { supabase } from '../../../auth/supabaseClient';

export interface HealthProfileOption {
  id: string;
  full_name: string;
}

function requireSupabase() {
  if (!supabase) throw new Error('Profile service is not configured.');
  return supabase;
}

export async function listOwnedHealthProfiles(userId: string): Promise<HealthProfileOption[]> {
  const client = requireSupabase();
  const { data, error } = await client
    .from('health_profiles')
    .select('id, full_name')
    .eq('user_id', userId)
    .order('created_at', { ascending: true });
  if (error) throw new Error('Could not load your health profiles. Check your connection and try again.');
  return (data ?? []) as HealthProfileOption[];
}

export async function createOwnedHealthProfile(
  userId: string,
  fullName: string
): Promise<HealthProfileOption> {
  const client = requireSupabase();
  const { data: authData, error: authError } = await client.auth.getUser();
  if (authError || authData.user?.id !== userId) {
    throw new Error('Your sign-in session changed. Sign in again before creating a profile.');
  }
  const name = fullName.trim();
  if (!name) throw new Error('Add your name to your account before creating a health profile.');
  const { data, error } = await client
    .from('health_profiles')
    .insert({ user_id: userId, full_name: name })
    .select('id, full_name')
    .single();
  if (error || !data) throw new Error('Could not create your health profile. Check your access and try again.');
  return { id: data.id, full_name: data.full_name };
}
