import { ReactNode, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import type { Session } from '@supabase/supabase-js';
import { setAccessTokenProvider } from './accessTokenProvider';
import {
  AuthContext,
  type AuthContextValue,
  type SignupInput,
  type SignupResult,
} from './authContext';
import {
  isSupabaseConfigured,
  supabase,
  supabaseConfigError,
} from './supabaseClient';

interface AuthProviderProps {
  children: ReactNode;
}

export function AuthProvider({ children }: AuthProviderProps) {
  const queryClient = useQueryClient();
  const [session, setSession] = useState<Session | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(() => Boolean(supabase));
  const authEventReceivedRef = useRef(false);

  const syncTokenProvider = useCallback((activeSession: Session | null) => {
    const client = supabase;
    if (!client || !activeSession?.access_token) {
      setAccessTokenProvider(null);
      return;
    }

    setAccessTokenProvider(async () => {
      const { data, error } = await client.auth.getSession();
      if (error) return null;
      return data.session?.access_token ?? null;
    });
  }, []);

  useEffect(() => {
    const client = supabase;
    if (!client) {
      setAccessTokenProvider(null);
      setSession(null);
      setIsLoading(false);
      return undefined;
    }

    let isMounted = true;
    authEventReceivedRef.current = false;

    const {
      data: { subscription },
    } = client.auth.onAuthStateChange((_event, nextSession) => {
      if (!isMounted) return;
      authEventReceivedRef.current = true;
      setSession(nextSession);
      syncTokenProvider(nextSession);
      setIsLoading(false);
    });

    void client.auth
      .getSession()
      .then(({ data, error }) => {
        if (!isMounted || authEventReceivedRef.current) return;
        const restoredSession = error ? null : data.session;
        setSession(restoredSession);
        syncTokenProvider(restoredSession);
        setIsLoading(false);
      })
      .catch(() => {
        if (!isMounted || authEventReceivedRef.current) return;
        setSession(null);
        setAccessTokenProvider(null);
        setIsLoading(false);
      });

    return () => {
      isMounted = false;
      subscription.unsubscribe();
      setAccessTokenProvider(null);
    };
  }, [syncTokenProvider]);

  const login = useCallback(
    async (email: string, password: string): Promise<void> => {
      if (!supabase) {
        throw new Error(
          supabaseConfigError ||
            'Supabase authentication is not configured in this environment.'
        );
      }

      const { data, error } = await supabase.auth.signInWithPassword({
        email: email.trim(),
        password,
      });

      if (error) {
        throw new Error(error.message);
      }

      setSession(data.session);
      syncTokenProvider(data.session);
    },
    [syncTokenProvider]
  );

  const signup = useCallback(
    async ({ fullName, email, password }: SignupInput): Promise<SignupResult> => {
      if (!supabase) {
        throw new Error(
          supabaseConfigError ||
            'Supabase authentication is not configured in this environment.'
        );
      }

      const { data, error } = await supabase.auth.signUp({
        email: email.trim(),
        password,
        options: {
          data: {
            full_name: fullName.trim(),
          },
        },
      });

      if (error) {
        throw new Error(error.message);
      }

      setSession(data.session);
      syncTokenProvider(data.session);

      return {
        needsEmailConfirmation: !data.session,
      };
    },
    [syncTokenProvider]
  );

  const logout = useCallback(async (): Promise<void> => {
    setAccessTokenProvider(null);
    setSession(null);
    queryClient.clear();

    if (!supabase) return;
    const { error } = await supabase.auth.signOut();
    if (error) {
      throw new Error(error.message);
    }
  }, [queryClient]);

  const value = useMemo<AuthContextValue>(
    () => ({
      user: session?.user ?? null,
      session,
      accessToken: session?.access_token ?? null,
      isLoading,
      isAuthenticated: Boolean(session?.user && session?.access_token),
      isConfigured: isSupabaseConfigured,
      configError: supabaseConfigError,
      login,
      signup,
      logout,
    }),
    [session, isLoading, login, signup, logout]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
