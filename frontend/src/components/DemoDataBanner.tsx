import { Info } from 'lucide-react';

interface DemoDataBannerProps {
  context?: string;
}

export function DemoDataBanner({
  context = 'Showing clearly labelled DEMO DATA for frontend development. No real patient records are displayed, and backend verification is simulated.',
}: DemoDataBannerProps) {
  return (
    <div
      role="note"
      aria-label="Demo data notice"
      className="flex items-start gap-3 rounded-xl border border-sky-200 bg-sky-50/80 px-4 py-3 text-sm text-sky-900"
    >
      <Info className="mt-0.5 h-4 w-4 shrink-0 text-sky-600" aria-hidden="true" />
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <span className="inline-flex items-center rounded-md bg-sky-100 px-2 py-0.5 text-xs font-semibold tracking-wide text-sky-800 uppercase">
          Demo Data
        </span>
        <span className="text-sky-800">{context}</span>
      </div>
    </div>
  );
}
