import React from 'react';
import { publicEnv } from '../services/env';

export const PrivacyPolicyPage: React.FC = () => {
  return (
    <article className="space-y-4 rounded-lg border border-slate-200 bg-white p-6">
      <header>
        <h1 className="text-2xl font-bold text-slate-900">Privacy Policy (India DPDP Act 2023 Draft)</h1>
        <p className="mt-1 text-sm text-slate-600">
          Policy Version: <code>{publicEnv.privacyPolicyVersion}</code>
        </p>
      </header>

      <div
        role="alert"
        className="rounded-md border border-rose-300 bg-rose-50 p-3 text-sm text-rose-950"
      >
        <strong>[PLACEHOLDER — LEGAL REVIEW REQUIRED]:</strong> A qualified Indian advocate/privacy
        counsel must review, complete, and approve this Privacy Policy before commercial launch.
      </div>

      <section className="space-y-2 text-sm leading-relaxed text-slate-800">
        <h2 className="text-base font-semibold text-slate-900">1. Data Fiduciary &amp; Grievance Officer</h2>
        <p>
          [PLACEHOLDER: Insert legal entity name, registered Indian address, and Grievance Officer
          contact email/phone and response SLA as required under the Digital Personal Data Protection
          Act, 2023.]
        </p>

        <h2 className="text-base font-semibold text-slate-900">2. Personal &amp; Health Data Collected</h2>
        <p>
          Chikitsa processes account identifiers and documents you upload (prescriptions, lab reports,
          bills) strictly with your explicit, versioned consent.
        </p>

        <h2 className="text-base font-semibold text-slate-900">3. Purpose, Retention &amp; India Storage</h2>
        <p>
          Primary database rows and document files are configured for India regions (Supabase Mumbai
          <code>ap-south-1</code> and Cloud Run <code>asia-south1</code>). Records are retained until
          you delete them or delete your account, subject to your configured retention schedule.
        </p>

        <h2 className="text-base font-semibold text-slate-900">4. AI Processing Disclosure</h2>
        <p>
          Document extraction is invoked strictly from our backend using the Google Gemini API.
          [PLACEHOLDER: Confirm paid-tier non-training terms and cross-border transfer disclosures if
          applicable with legal counsel.]
        </p>

        <h2 className="text-base font-semibold text-slate-900">5. Children&apos;s Data &amp; Nominee Access</h2>
        <p>
          [PLACEHOLDER: Counsel to finalize verifiable parental/guardian consent rules for minors
          under 18 and nominee/caregiver access rules under Section 9 and Section 14 of the DPDP Act
          2023.]
        </p>

        <h2 className="text-base font-semibold text-slate-900">6. Your Rights</h2>
        <p>
          You can export your data, withdraw consent for future processing, or permanently delete
          your account and stored files at any time from the Privacy &amp; Data Controls page.
        </p>
      </section>
    </article>
  );
};
