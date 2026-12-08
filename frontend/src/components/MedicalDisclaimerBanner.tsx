import React from 'react';

export const MedicalDisclaimerBanner: React.FC = () => {
  return (
    <aside
      role="note"
      aria-label="Medical Disclaimer"
      className="border-b border-amber-300 bg-amber-50 px-4 py-2 text-sm text-amber-950"
    >
      <div className="mx-auto max-w-5xl">
        <strong>Medical Disclaimer:</strong> Chikitsa organises health information for personal
        record-keeping only. It does not diagnose, prescribe, or replace professional medical advice.
      </div>
    </aside>
  );
};
