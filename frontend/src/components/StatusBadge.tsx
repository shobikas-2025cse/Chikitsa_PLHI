import { CheckCircle2, Clock, ShieldAlert } from 'lucide-react';

export type VerificationStatus = 'verified' | 'pending_verification' | 'unverified';

interface StatusBadgeProps {
  status: VerificationStatus;
  isDemo?: boolean;
}

const statusConfig: Record<
  VerificationStatus,
  {
    label: string;
    classes: string;
    icon: typeof CheckCircle2;
  }
> = {
  verified: {
    label: 'Confirmed by Verification',
    classes: 'border-emerald-200 bg-emerald-50 text-emerald-800',
    icon: CheckCircle2,
  },
  pending_verification: {
    label: 'Pending Verification',
    classes: 'border-amber-200 bg-amber-50 text-amber-800',
    icon: Clock,
  },
  unverified: {
    label: 'Unverified',
    classes: 'border-slate-200 bg-slate-100 text-slate-700',
    icon: ShieldAlert,
  },
};

/**
 * Displays the record verification status reported by the backend verification module.
 * Frontend labels are purely informational and never treated as proof of authorization.
 */
export function StatusBadge({ status, isDemo = false }: StatusBadgeProps) {
  const config = statusConfig[status];
  const Icon = config.icon;

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${config.classes}`}
      title={
        isDemo
          ? `${config.label} (Simulated in Demo Mode — backend authorization required in production)`
          : config.label
      }
    >
      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
      <span>{isDemo ? `${config.label} (Demo)` : config.label}</span>
    </span>
  );
}
