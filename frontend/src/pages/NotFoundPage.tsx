import { Link } from 'react-router-dom';
import { ArrowLeft, Compass } from 'lucide-react';
import { useDocumentTitle } from '../hooks/useDocumentTitle';

export function NotFoundPage() {
  useDocumentTitle('Page Not Found');

  return (
    <div className="flex min-h-[60vh] flex-col items-center justify-center text-center">
      <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-[#E5EEE7] text-[#3F806F]">
        <Compass className="h-6 w-6" aria-hidden="true" />
      </div>
      <h1 className="text-xl font-semibold text-[#283A35]">Page not found</h1>
      <p className="mt-1.5 max-w-md text-sm text-[#78847E]">
        The route you requested does not exist or belongs to a module that has
        not been mounted yet.
      </p>
      <Link
        to="/health"
        className="mt-5 inline-flex items-center gap-2 rounded-lg bg-[#3F806F] px-4 py-2 text-sm font-medium text-white hover:bg-[#356c5e]"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden="true" />
        Return to Health Dashboard
      </Link>
    </div>
  );
}
