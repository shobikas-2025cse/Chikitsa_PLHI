import React from 'react';
import type { SeverityLevel } from '../../types/symptoms';

interface SeveritySelectorProps {
  value: SeverityLevel;
  onChange: (level: SeverityLevel) => void;
  disabled?: boolean;
}

const OPTIONS: Array<{
  value: SeverityLevel;
  label: string;
  symbol: string;
  helper: string;
  activeClass: string;
}> = [
  {
    value: 'mild',
    label: 'Mild',
    symbol: '○',
    helper: 'Noticeable, easy to manage',
    activeClass: 'border-emerald-700 bg-emerald-50 text-emerald-950 ring-2 ring-emerald-600',
  },
  {
    value: 'moderate',
    label: 'Moderate',
    symbol: '◐',
    helper: 'Affects comfort or routine',
    activeClass: 'border-amber-700 bg-amber-50 text-amber-950 ring-2 ring-amber-600',
  },
  {
    value: 'severe',
    label: 'Severe',
    symbol: '▲',
    helper: 'Hard to tolerate or intense',
    activeClass: 'border-rose-700 bg-rose-50 text-rose-950 ring-2 ring-rose-600',
  },
];

export const SeveritySelector: React.FC<SeveritySelectorProps> = ({
  value,
  onChange,
  disabled = false,
}) => {
  return (
    <fieldset className="space-y-2" disabled={disabled}>
      <legend className="block text-sm font-medium text-slate-900">
        How would you rate it? <span className="text-rose-700">*</span>
      </legend>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
        {OPTIONS.map((opt) => {
          const selected = value === opt.value;
          return (
            <label
              key={opt.value}
              className={`flex cursor-pointer items-start gap-2 rounded-md border p-3 text-sm transition focus-within:outline focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-emerald-700 ${
                selected
                  ? opt.activeClass
                  : 'border-slate-300 bg-white text-slate-900 hover:bg-slate-50'
              }`}
            >
              <input
                type="radio"
                name="symptom-severity"
                value={opt.value}
                checked={selected}
                onChange={() => onChange(opt.value)}
                className="mt-1 h-4 w-4 accent-emerald-700"
              />
              <span>
                <span className="flex items-center gap-1.5 font-semibold">
                  <span aria-hidden="true">{opt.symbol}</span>
                  <span>{opt.label}</span>
                </span>
                <span className="mt-0.5 block text-xs text-slate-700">{opt.helper}</span>
              </span>
            </label>
          );
        })}
      </div>
    </fieldset>
  );
};
