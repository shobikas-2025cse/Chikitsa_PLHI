import React, { useState } from 'react';
import { MedicalDisclaimerBanner } from './components/MedicalDisclaimerBanner';
import { DashboardPage } from './pages/DashboardPage';
import { PrivacyControlsPage } from './pages/PrivacyControlsPage';
import { PrivacyPolicyPage } from './pages/PrivacyPolicyPage';
import { SymptomTrackingPage } from './pages/SymptomTrackingPage';
import { TermsOfUsePage } from './pages/TermsOfUsePage';

type ActiveTab = 'dashboard' | 'symptoms' | 'privacy-controls' | 'privacy' | 'terms';

export const App: React.FC = () => {
  const [tab, setTab] = useState<ActiveTab>('dashboard');

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:rounded focus:bg-white focus:p-2 focus:text-slate-900"
      >
        Skip to main content
      </a>

      <MedicalDisclaimerBanner />

      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-4 px-4 py-3">
          <span className="text-lg font-bold text-emerald-800">Chikitsa</span>
          <nav aria-label="Primary navigation" className="flex flex-wrap gap-2 text-sm">
            {(
              [
                ['dashboard', 'Records'],
                ['symptoms', 'Symptoms'],
                ['privacy-controls', 'Privacy Controls'],
                ['privacy', 'Privacy Policy'],
                ['terms', 'Terms'],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                onClick={() => setTab(key)}
                aria-current={tab === key ? 'page' : undefined}
                className={`rounded-md px-3 py-1.5 font-medium ${
                  tab === key
                    ? 'bg-emerald-700 text-white'
                    : 'text-slate-800 hover:bg-slate-100'
                }`}
              >
                {label}
              </button>
            ))}
          </nav>
        </div>
      </header>

      <main id="main-content" className="mx-auto max-w-5xl px-4 py-6">
        {tab === 'dashboard' && <DashboardPage />}
        {tab === 'symptoms' && <SymptomTrackingPage />}
        {tab === 'privacy-controls' && <PrivacyControlsPage />}
        {tab === 'privacy' && <PrivacyPolicyPage />}
        {tab === 'terms' && <TermsOfUsePage />}
      </main>
    </div>
  );
};

export default App;
