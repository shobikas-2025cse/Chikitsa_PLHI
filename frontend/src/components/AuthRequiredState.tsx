import { KeyRound, LogIn, RefreshCw } from 'lucide-react';
import { Link, useLocation } from 'react-router-dom';

interface AuthRequiredStateProps {
  featureName?: string;
  onRetry?: () => void;
}

/**
 * Displayed when no Supabase access token is registered via accessTokenProvider
 * or when the backend responds with 401 Unauthorized.
 */
export function AuthRequiredState({
  featureName = 'your health records',
  onRetry,
}: AuthRequiredStateProps) {
  const location = useLocation();

  return (
    <section
      role="status"
      aria-label="Sign in required"
      className="flex flex-col items-center justify-center rounded-xl border border-[#D4E4DC] bg-[#FFFFFF] px-6 py-12 text-center"
    >
      <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-[#E5EEE7] text-[#3F806F]">
        <KeyRound className="h-5 w-5" aria-hidden="true" />
      </div>
      <h2 className="text-base font-semibold text-[#283A35]">
        Sign-in required
      </h2>
      <p className="mt-1.5 max-w-md text-sm text-[#78847E]">
        Sign in with your Chikitsa account to access {featureName}. No private
        medical records are requested or displayed without an authenticated
        session token.
      </p>
      <div className="mt-4 flex flex-wrap items-center justify-center gap-2.5">
        <Link
          to="/login"
          state={{ from: location }}
          className="inline-flex items-center gap-2 rounded-lg bg-[#3F806F] px-4 py-2 text-sm font-semibold text-white hover:bg-[#356c5e]"
        >
          <LogIn className="h-4 w-4" aria-hidden="true" />
          Sign In
        </Link>
        {onRetry ? (
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex items-center gap-2 rounded-lg border border-[#D4E4DC] bg-[#E5EEE7] px-4 py-2 text-sm font-medium text-[#283A35] hover:bg-[#D4E4DC] focus:outline-none focus:ring-2 focus:ring-[#3F806F]/30"
          >
            <RefreshCw className="h-4 w-4 text-[#3F806F]" aria-hidden="true" />
            Check session again
          </button>
        ) : null}
      </div>
    </section>
  );
}
