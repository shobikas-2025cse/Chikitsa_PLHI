import { ReactNode } from 'react';
import { Card } from '../../../components';

interface MetricCardProps {
  label: string;
  value: string | number;
  sublabel?: string;
  icon?: ReactNode;
}

export function MetricCard({
  label,
  value,
  sublabel,
  icon,
}: MetricCardProps) {
  return (
    <Card className="flex flex-col justify-between transition-colors hover:border-[#D4E4DC]">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xs font-medium tracking-wide text-[#78847E] uppercase">
            {label}
          </p>
          <div className="mt-2 text-2xl font-semibold tracking-tight text-[#283A35]">
            {value}
          </div>
        </div>
        {icon ? (
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[#E5EEE7] text-[#3F806F]">
            {icon}
          </div>
        ) : null}
      </div>
      {sublabel ? (
        <p className="mt-2.5 text-xs text-[#78847E]">{sublabel}</p>
      ) : null}
    </Card>
  );
}
