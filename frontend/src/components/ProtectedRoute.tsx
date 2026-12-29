import { ReactNode } from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { Loader2 } from 'lucide-react';
import { useAuth } from '../auth';

interface ProtectedRouteProps {
  children: ReactNode;
}

/**
 * Guards private health routes, displaying a loading state while Supabase restores
 * the session and redirecting unauthenticated visitors to /login with return path.
 */
export function ProtectedRoute({ children }: ProtectedRouteProps) {
  const { isAuthenticated, isLoading } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return (
      <div
        role="status"
        aria-live="polite"
        className="flex min-h-screen flex-col items-center justify-center bg-[#F7F8F4] px-4 text-center"
      >
        <Loader2
          className="h-7 w-7 animate-spin text-[#3F806F]"
          aria-hidden="true"
        />
        <p className="mt-3 text-sm font-medium text-[#78847E]">
          Restoring your session...
        </p>
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  return <>{children}</>;
}
