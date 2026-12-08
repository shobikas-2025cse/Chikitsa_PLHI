import { Loader2 } from 'lucide-react';

interface LoadingStateProps {
  label?: string;
}

export function LoadingState({ label = 'Loading health records...' }: LoadingStateProps) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="flex flex-col items-center justify-center rounded-xl border border-slate-200 bg-white px-6 py-12 text-center"
    >
      <Loader2
        className="h-6 w-6 animate-spin text-teal-600"
        aria-hidden="true"
      />
      <p className="mt-3 text-sm font-medium text-slate-600">{label}</p>
    </div>
  );
}
