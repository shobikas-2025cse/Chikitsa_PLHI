import type { ReferenceRange } from '../types/health.types';

export function formatReportDate(value: string | null | undefined): string {
  if (!value) return 'Date unavailable';
  const date = new Date(`${value.slice(0, 10)}T00:00:00`);
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleDateString(undefined, {
        year: 'numeric',
        month: 'short',
        day: 'numeric',
      });
}

export function formatShortDate(value: string | null | undefined): string {
  if (!value) return 'Undated';
  const date = new Date(`${value.slice(0, 10)}T00:00:00`);
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleDateString(undefined, {
        month: 'short',
        day: 'numeric',
        year: '2-digit',
      });
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return '';
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime())
    ? value
    : parsed.toLocaleString(undefined, {
        month: 'short',
        day: 'numeric',
        year: 'numeric',
        hour: 'numeric',
        minute: '2-digit',
      });
}

export function formatReferenceRange(
  range: Pick<ReferenceRange, 'min' | 'max'> | null | undefined
): string {
  if (!range) return 'Not provided';
  const { min, max } = range;
  if (min == null && max == null) return 'Not provided';
  if (min == null) return `≤ ${max}`;
  if (max == null) return `≥ ${min}`;
  return `${min} – ${max}`;
}
