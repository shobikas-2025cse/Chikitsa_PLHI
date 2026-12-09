import { useEffect } from 'react';

/** Returns the current authenticated user's access token, or null without a session. */
export type AccessTokenProvider = () => string | null | Promise<string | null>;

export class AuthenticationRequiredError extends Error {
  readonly code = 'AUTH_REQUIRED';

  constructor(message = 'Sign in is required to view your health records.') {
    super(message);
    this.name = 'AuthenticationRequiredError';
  }
}

let currentProvider: AccessTokenProvider | null = null;
let providerRegistration = 0;

/** Register a callback backed by the shared Supabase browser session. */
export function registerAccessTokenProvider(
  provider: AccessTokenProvider
): () => void {
  const registration = ++providerRegistration;
  currentProvider = provider;
  return () => {
    if (providerRegistration === registration) {
      currentProvider = null;
      providerRegistration += 1;
    }
  };
}

/** Imperative integration option for non-React shared auth providers. */
export function setAccessTokenProvider(
  provider: AccessTokenProvider | null
): void {
  providerRegistration += 1;
  currentProvider = provider;
}

/** Resolve the latest token on every API request; never cache it in browser storage. */
export async function getAccessToken(): Promise<string> {
  if (!currentProvider) throw new AuthenticationRequiredError();
  const token = await currentProvider();
  if (!token?.trim()) throw new AuthenticationRequiredError();
  return token;
}

/** Use inside the existing auth provider to connect its current-session callback. */
export function useAccessTokenProvider(
  provider: AccessTokenProvider | null | undefined
): void {
  useEffect(() => {
    if (!provider) return undefined;
    return registerAccessTokenProvider(provider);
  }, [provider]);
}

export function isAuthenticationRequired(error: unknown): error is AuthenticationRequiredError {
  return error instanceof AuthenticationRequiredError || (
    typeof error === 'object' &&
    error !== null &&
    'code' in error &&
    error.code === 'AUTH_REQUIRED'
  );
}
