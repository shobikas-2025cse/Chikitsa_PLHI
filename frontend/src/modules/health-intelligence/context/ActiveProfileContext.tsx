import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useAuth } from '../../../auth';
import { HEALTH_INTELLIGENCE_QUERY_KEY } from '../services/documentWorkflow';
import { listFamilyProfiles } from '../services/healthProfiles';
import type { FamilyProfile } from '../types/health.types';

const STORAGE_KEY_PREFIX = 'chikitsa.activeProfileId.';

export interface ActiveProfileContextValue {
  profiles: FamilyProfile[];
  allProfiles: FamilyProfile[];
  activeProfileId: string;
  activeProfile: FamilyProfile | null;
  isLoading: boolean;
  isError: boolean;
  setActiveProfileId: (profileId: string) => void;
  refreshProfiles: () => Promise<void>;
}

const ActiveProfileContext = createContext<ActiveProfileContextValue | null>(
  null
);

export function formatRelationshipLabel(relationship: string | null | undefined): string {
  const cleaned = (relationship || 'self').trim().toLowerCase();
  if (!cleaned) return 'Self';
  return cleaned.charAt(0).toUpperCase() + cleaned.slice(1);
}

export function formatSexCategoryLabel(sex: string | null | undefined): string | null {
  switch ((sex || '').trim().toLowerCase()) {
    case 'female':
      return 'Female';
    case 'male':
      return 'Male';
    case 'intersex':
      return 'Intersex';
    case 'unspecified':
      return 'Unspecified';
    default:
      return null;
  }
}

export function formatProfileDemographics(profile: FamilyProfile | null | undefined): string {
  if (!profile) return '';
  const parts: string[] = [formatRelationshipLabel(profile.relationship)];
  if (typeof profile.age_years === 'number') {
    parts.push(`${profile.age_years} yrs`);
  }
  const sexLabel = formatSexCategoryLabel(profile.sex_category);
  if (sexLabel && sexLabel !== 'Unspecified') {
    parts.push(sexLabel);
  }
  return parts.join(' · ');
}

export function ActiveProfileProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const userId = user?.id ?? '';

  const [storedProfileId, setStoredProfileId] = useState<string>('');

  useEffect(() => {
    if (!userId || typeof window === 'undefined') {
      setStoredProfileId('');
      return;
    }
    try {
      setStoredProfileId(
        window.localStorage.getItem(`${STORAGE_KEY_PREFIX}${userId}`) ?? ''
      );
    } catch {
      setStoredProfileId('');
    }
  }, [userId]);

  const profilesQuery = useQuery({
    queryKey: [...HEALTH_INTELLIGENCE_QUERY_KEY, 'family-profiles', userId],
    queryFn: () => listFamilyProfiles(true),
    enabled: Boolean(userId),
  });

  const allProfiles = useMemo(
    () => profilesQuery.data?.profiles ?? [],
    [profilesQuery.data]
  );
  const activeProfiles = useMemo(
    () => allProfiles.filter((profile) => !profile.is_archived),
    [allProfiles]
  );

  const activeProfile = useMemo(() => {
    if (activeProfiles.length === 0) return null;
    const matched = activeProfiles.find((p) => p.id === storedProfileId);
    return matched ?? activeProfiles[0];
  }, [activeProfiles, storedProfileId]);

  const activeProfileId = activeProfile?.id ?? '';

  useEffect(() => {
    if (!userId || !activeProfileId || typeof window === 'undefined') return;
    if (storedProfileId !== activeProfileId) {
      setStoredProfileId(activeProfileId);
      try {
        window.localStorage.setItem(
          `${STORAGE_KEY_PREFIX}${userId}`,
          activeProfileId
        );
      } catch {
        // Ignore storage restrictions cleanly.
      }
    }
  }, [activeProfileId, storedProfileId, userId]);

  const setActiveProfileId = useCallback(
    (nextId: string) => {
      if (!nextId) return;
      setStoredProfileId(nextId);
      if (userId && typeof window !== 'undefined') {
        try {
          window.localStorage.setItem(`${STORAGE_KEY_PREFIX}${userId}`, nextId);
        } catch {
          // Ignore storage restrictions cleanly.
        }
      }
    },
    [userId]
  );

  const refreshProfiles = useCallback(async () => {
    await queryClient.invalidateQueries({
      queryKey: [...HEALTH_INTELLIGENCE_QUERY_KEY, 'family-profiles'],
    });
    await queryClient.invalidateQueries({
      queryKey: [...HEALTH_INTELLIGENCE_QUERY_KEY, 'profiles'],
    });
  }, [queryClient]);

  const value = useMemo<ActiveProfileContextValue>(
    () => ({
      profiles: activeProfiles,
      allProfiles,
      activeProfileId,
      activeProfile,
      isLoading: profilesQuery.isLoading,
      isError: profilesQuery.isError,
      setActiveProfileId,
      refreshProfiles,
    }),
    [
      activeProfiles,
      allProfiles,
      activeProfileId,
      activeProfile,
      profilesQuery.isLoading,
      profilesQuery.isError,
      setActiveProfileId,
      refreshProfiles,
    ]
  );

  return (
    <ActiveProfileContext.Provider value={value}>
      {children}
    </ActiveProfileContext.Provider>
  );
}

const FALLBACK_VALUE: ActiveProfileContextValue = {
  profiles: [],
  allProfiles: [],
  activeProfileId: '',
  activeProfile: null,
  isLoading: false,
  isError: false,
  setActiveProfileId: () => undefined,
  refreshProfiles: async () => undefined,
};

export function useActiveProfile(): ActiveProfileContextValue {
  return useContext(ActiveProfileContext) ?? FALLBACK_VALUE;
}
