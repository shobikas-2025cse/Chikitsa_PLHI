import { createContext } from 'react';
import type { Session, User } from '@supabase/supabase-js';

export interface SignupInput {
  fullName: string;
  email: string;
  password: string;
}

export interface SignupResult {
  needsEmailConfirmation: boolean;
}

export interface AuthContextValue {
  user: User | null;
  session: Session | null;
  accessToken: string | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  isConfigured: boolean;
  configError: string | null;
  login: (email: string, password: string) => Promise<void>;
  signup: (input: SignupInput) => Promise<SignupResult>;
  logout: () => Promise<void>;
}

export const AuthContext = createContext<AuthContextValue | undefined>(
  undefined
);
