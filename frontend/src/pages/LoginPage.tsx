import { FormEvent, useState } from 'react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  Eye,
  EyeOff,
  HeartPulse,
  Loader2,
  LogIn,
} from 'lucide-react';
import { useAuth } from '../auth';
import { useDocumentTitle } from '../hooks/useDocumentTitle';

interface RedirectState {
  from?: {
    pathname?: string;
    search?: string;
    hash?: string;
  };
}

function getRedirectTarget(state: unknown): string {
  const from = (state as RedirectState | null)?.from;
  if (!from?.pathname || from.pathname === '/login' || from.pathname === '/signup') {
    return '/health';
  }
  return `${from.pathname}${from.search ?? ''}${from.hash ?? ''}`;
}

export function LoginPage() {
  useDocumentTitle('Sign In');
  const { isAuthenticated, isLoading, isConfigured, configError, login } =
    useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const redirectTo = getRedirectTarget(location.state);

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState('');

  if (isLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#F7F8F4] px-4">
        <div className="flex flex-col items-center gap-3 text-center">
          <Loader2
            className="h-7 w-7 animate-spin text-[#3F806F]"
            aria-hidden="true"
          />
          <p className="text-sm font-medium text-[#78847E]">
            Restoring your session...
          </p>
        </div>
      </div>
    );
  }

  if (isAuthenticated) {
    return <Navigate to={redirectTo} replace />;
  }

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const trimmedEmail = email.trim();
    if (!trimmedEmail || !password) {
      setErrorMessage('Enter both your email address and password.');
      return;
    }

    setErrorMessage('');
    setSubmitting(true);
    try {
      await login(trimmedEmail, password);
      navigate(redirectTo, { replace: true });
    } catch (error) {
      setErrorMessage(
        error instanceof Error
          ? error.message
          : 'Unable to sign in. Check your credentials and try again.'
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-[#F7F8F4] px-4 py-10 text-[#283A35]">
      <div className="w-full max-w-md space-y-6">
        <div className="flex flex-col items-center text-center">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-[#3F806F] text-white">
            <HeartPulse className="h-6 w-6" aria-hidden="true" />
          </div>
          <h1 className="mt-4 text-2xl font-semibold tracking-tight text-[#283A35]">
            Sign in to Chikitsa
          </h1>
          <p className="mt-1 text-sm text-[#78847E]">
            Access your personal longitudinal health memory and copilot.
          </p>
        </div>

        <div className="rounded-2xl border border-[#E5E9E5] bg-[#FFFFFF] p-6 sm:p-7">
          {!isConfigured && configError ? (
            <div
              role="alert"
              className="mb-5 flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-3 text-xs text-amber-900"
            >
              <AlertCircle
                className="mt-0.5 h-4 w-4 shrink-0 text-amber-700"
                aria-hidden="true"
              />
              <div>
                <p className="font-semibold">Supabase setup required</p>
                <p className="mt-0.5">{configError}</p>
              </div>
            </div>
          ) : null}

          {errorMessage ? (
            <div
              role="alert"
              className="mb-5 flex items-start gap-2.5 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-3 text-xs text-rose-800"
            >
              <AlertCircle
                className="mt-0.5 h-4 w-4 shrink-0 text-rose-700"
                aria-hidden="true"
              />
              <span>{errorMessage}</span>
            </div>
          ) : null}

          <form onSubmit={handleSubmit} className="space-y-4" noValidate>
            <div>
              <label
                htmlFor="login-email"
                className="mb-1.5 block text-xs font-semibold text-[#283A35]"
              >
                Email address
              </label>
              <input
                id="login-email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                disabled={submitting}
                placeholder="you@example.com"
                className="w-full rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] px-3.5 py-2.5 text-sm text-[#283A35] placeholder:text-[#78847E] focus:border-[#3F806F] focus:outline-none focus:ring-2 focus:ring-[#3F806F]/20 disabled:bg-[#F7F8F4]"
              />
            </div>

            <div>
              <label
                htmlFor="login-password"
                className="mb-1.5 block text-xs font-semibold text-[#283A35]"
              >
                Password
              </label>
              <div className="relative">
                <input
                  id="login-password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  disabled={submitting}
                  placeholder="Enter your password"
                  className="w-full rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] py-2.5 pr-11 pl-3.5 text-sm text-[#283A35] placeholder:text-[#78847E] focus:border-[#3F806F] focus:outline-none focus:ring-2 focus:ring-[#3F806F]/20 disabled:bg-[#F7F8F4]"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  className="absolute top-1/2 right-2.5 -translate-y-1/2 rounded-md p-1.5 text-[#78847E] hover:bg-[#E5EEE7] hover:text-[#283A35]"
                >
                  {showPassword ? (
                    <EyeOff className="h-4 w-4" aria-hidden="true" />
                  ) : (
                    <Eye className="h-4 w-4" aria-hidden="true" />
                  )}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={submitting || !isConfigured}
              className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-[#3F806F] px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-[#356c5e] focus:outline-none focus:ring-2 focus:ring-[#3F806F]/30 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  Signing in...
                </>
              ) : (
                <>
                  <LogIn className="h-4 w-4" aria-hidden="true" />
                  Sign In
                </>
              )}
            </button>
          </form>

          <p className="mt-5 border-t border-[#E5E9E5] pt-4 text-center text-xs text-[#78847E]">
            Don&apos;t have a Chikitsa account?{' '}
            <Link
              to="/signup"
              state={location.state}
              className="font-semibold text-[#3F806F] hover:underline"
            >
              Create an account
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
