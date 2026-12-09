import { ReactNode } from 'react';

interface CardProps {
  children: ReactNode;
  className?: string;
  padding?: 'none' | 'sm' | 'md' | 'lg';
}

const paddingClasses: Record<NonNullable<CardProps['padding']>, string> = {
  none: '',
  sm: 'p-4',
  md: 'p-5',
  lg: 'p-6',
};

export function Card({
  children,
  className = '',
  padding = 'md',
}: CardProps) {
  return (
    <section
      className={`rounded-xl border border-[#E5E9E5] bg-[#FFFFFF] ${paddingClasses[padding]} ${className}`}
    >
      {children}
    </section>
  );
}
