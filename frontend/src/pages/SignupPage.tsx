import { FormEvent, useState } from 'react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  CheckCircle2,
  Eye,
  EyeOff,
  HeartPulse,
  Loader2,
  UserPlus,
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

export function SignupPage() {
  useDocumentTitle('Create Account');
  const { isAuthenticated, isLoading, isConfigured, configError, signup } =
    useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const redirectTo = getRedirectTarget(location.state);

  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState('');
  const [confirmationEmail, setConfirmationEmail] = useState<string | null>(
    null
  );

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
    const trimmedName = fullName.trim();
    const trimmedEmail = email.trim();

    if (!trimmedName) {
      setErrorMessage('Enter your full name.');
      return;
    }
    if (!trimmedEmail || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmedEmail)) {
      setErrorMessage('Enter a valid email address.');
      return;
    }
    if (password.length < 6) {
      setErrorMessage('Password must be at least 6 characters long.');
      return;
    }
    if (password !== confirmPassword) {
      setErrorMessage('Passwords do not match.');
      return;
    }

    setErrorMessage('');
    setSubmitting(true);
    try {
      const result = await signup({
        fullName: trimmedName,
        email: trimmedEmail,
        password,
      });

      if (result.needsEmailConfirmation) {
        setConfirmationEmail(trimmedEmail);
      } else {
        navigate(redirectTo, { replace: true });
      }
    } catch (error) {
      setErrorMessage(
        error instanceof Error
          ? error.message
          : 'Unable to create your account. Please try again.'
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
            Create your Chikitsa account
          </h1>
          <p className="mt-1 text-sm text-[#78847E]">
            Keep your verified health history private and organized.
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

          {confirmationEmail ? (
            <div className="space-y-4 text-center">
              <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-full bg-[#E5EEE7] text-[#3F806F]">
                <CheckCircle2 className="h-6 w-6" aria-hidden="true" />
              </div>
              <div className="space-y-1.5">
                <h2 className="text-base font-semibold text-[#283A35]">
                  Confirm your email address
                </h2>
                <p className="text-sm text-[#78847E]">
                  We sent a verification link to{' '}
                  <span className="font-medium text-[#283A35]">
                    {confirmationEmail}
                  </span>
                  . Confirm your email and then sign in to continue.
                </p>
              </div>
              <Link
                to="/login"
                state={location.state}
                className="inline-flex w-full items-center justify-center rounded-lg bg-[#3F806F] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#356c5e]"
              >
                Go to Sign In
              </Link>
            </div>
          ) : (
            <>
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
                    htmlFor="signup-full-name"
                    className="mb-1.5 block text-xs font-semibold text-[#283A35]"
                  >
                    Full name
                  </label>
                  <input
                    id="signup-full-name"
                    type="text"
                    autoComplete="name"
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    disabled={submitting}
                    placeholder="Enter your full name"
                    className="w-full rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] px-3.5 py-2.5 text-sm text-[#283A35] placeholder:text-[#78847E] focus:border-[#3F806F] focus:outline-none focus:ring-2 focus:ring-[#3F806F]/20 disabled:bg-[#F7F8F4]"
                  />
                </div>

                <div>
                  <label
                    htmlFor="signup-email"
                    className="mb-1.5 block text-xs font-semibold text-[#283A35]"
                  >
                    Email address
                  </label>
                  <input
                    id="signup-email"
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
                    htmlFor="signup-password"
                    className="mb-1.5 block text-xs font-semibold text-[#283A35]"
                  >
                    Password
                  </label>
                  <div className="relative">
                    <input
                      id="signup-password"
                      type={showPassword ? 'text' : 'password'}
                      autoComplete="new-password"
                      required
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      disabled={submitting}
                      placeholder="At least 6 characters"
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

                <div>
                  <label
                    htmlFor="signup-confirm-password"
                    className="mb-1.5 block text-xs font-semibold text-[#283A35]"
                  >
                    Confirm password
                  </label>
                  <div className="relative">
                    <input
                      id="signup-confirm-password"
                      type={showConfirmPassword ? 'text' : 'password'}
                      autoComplete="new-password"
                      required
                      value={confirmPassword}
                      onChange={(e) => setConfirmPassword(e.target.value)}
                      disabled={submitting}
                      placeholder="Re-enter your password"
                      className="w-full rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] py-2.5 pr-11 pl-3.5 text-sm text-[#283A35] placeholder:text-[#78847E] focus:border-[#3F806F] focus:outline-none focus:ring-2 focus:ring-[#3F806F]/20 disabled:bg-[#F7F8F4]"
                    />
                    <button
                      type="button"
                      onClick={() => setShowConfirmPassword((prev) => !prev)}
                      aria-label={
                        showConfirmPassword
                          ? 'Hide confirm password'
                          : 'Show confirm password'
                      }
                      className="absolute top-1/2 right-2.5 -translate-y-1/2 rounded-md p-1.5 text-[#78847E] hover:bg-[#E5EEE7] hover:text-[#283A35]"
                    >
                      {showConfirmPassword ? (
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
                      <Loader2
                        className="h-4 w-4 animate-spin"
                        aria-hidden="true"
                      />
                      Creating account...
                    </>
                  ) : (
                    <>
                      <UserPlus className="h-4 w-4" aria-hidden="true" />
                      Create Account
                    </>
                  )}
                </button>
              </form>

              <p className="mt-5 border-t border-[#E5E9E5] pt-4 text-center text-xs text-[#78847E]">
                Already have an account?{' '}
                <Link
                  to="/login"
                  state={location.state}
                  className="font-semibold text-[#3F806F] hover:underline"
                >
                  Sign in
                </Link>
              </p>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
