import { CheckCircle2, Clock, ShieldAlert } from 'lucide-react';

export type VerificationStatus = 'verified' | 'pending_verification' | 'unverified';

interface StatusBadgeProps {
  status: VerificationStatus;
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
    label: 'Verified',
    classes: 'border-[#D4E4DC] bg-[#E5EEE7] text-[#283A35]',
    icon: CheckCircle2,
  },
  pending_verification: {
    label: 'Pending Verification',
    classes: 'border-amber-200 bg-amber-50 text-amber-800',
    icon: Clock,
  },
  unverified: {
    label: 'Unverified',
    classes: 'border-[#E5E9E5] bg-[#F7F8F4] text-[#78847E]',
    icon: ShieldAlert,
  },
};

export function StatusBadge({ status }: StatusBadgeProps) {
  const config = statusConfig[status];
  const Icon = config.icon;

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${config.classes}`}
    >
      <Icon className="h-3.5 w-3.5 shrink-0 text-[#3F806F]" aria-hidden="true" />
      <span>{config.label}</span>
    </span>
  );
}
