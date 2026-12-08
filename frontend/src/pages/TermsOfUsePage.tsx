import React from 'react';
import { publicEnv } from '../services/env';

export const TermsOfUsePage: React.FC = () => {
  return (
    <article className="space-y-4 rounded-lg border border-slate-200 bg-white p-6">
      <header>
        <h1 className="text-2xl font-bold text-slate-900">Terms of Use &amp; Medical Disclaimer</h1>
        <p className="mt-1 text-sm text-slate-600">
          Terms Version: <code>{publicEnv.termsVersion}</code>
        </p>
      </header>

      <div
        role="alert"
        className="rounded-md border border-rose-300 bg-rose-50 p-3 text-sm text-rose-950"
      >
        <strong>[PLACEHOLDER — LEGAL REVIEW REQUIRED]:</strong> A qualified Indian lawyer must
        finalize these Terms of Use, governing law, dispute resolution, and liability clauses before
        commercial launch.
      </div>

      <section className="space-y-2 text-sm leading-relaxed text-slate-800">
        <h2 className="text-base font-semibold text-slate-900">1. Not Medical Advice</h2>
        <p>
          Chikitsa organises personal health documents and timelines. It does not diagnose,
          prescribe, treat, or replace professional medical advice from a registered medical
          practitioner. Always seek qualified clinical care for medical decisions or emergencies.
        </p>

        <h2 className="text-base font-semibold text-slate-900">2. User Verification Requirement</h2>
        <p>
          Automated extraction can make mistakes. You are responsible for reviewing and explicitly
          confirming AI-extracted fields before relying on them in your timeline, reminders, or
          doctor summaries.
        </p>

        <h2 className="text-base font-semibold text-slate-900">3. Governing Law</h2>
        <p>[PLACEHOLDER: Specify Indian governing law, jurisdiction, and arbitration/court forum.]</p>
      </section>
    </article>
  );
};
