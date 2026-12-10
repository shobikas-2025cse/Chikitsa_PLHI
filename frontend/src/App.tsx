import React, { useEffect, useState } from 'react';
import { MedicalDisclaimerBanner } from './components/MedicalDisclaimerBanner';
import { DashboardPage } from './pages/DashboardPage';
import { DoctorBriefPage } from './pages/DoctorBriefPage';
import { HospitalLocationRemindersPage } from './pages/HospitalLocationRemindersPage';
import { PrivacyControlsPage } from './pages/PrivacyControlsPage';
import { PrivacyPolicyPage } from './pages/PrivacyPolicyPage';
import { TermsOfUsePage } from './pages/TermsOfUsePage';
import {
  chikitsaApi,
  getStoredLocalSession,
  setStoredLocalSession,
} from './services/api';
import { getSupabaseClient } from './services/supabase';

type ActiveTab =
  | 'dashboard'
  | 'doctor-brief'
  | 'hospital-reminders'
  | 'privacy-controls'
  | 'privacy'
  | 'terms';

export const App: React.FC = () => {
  const [tab, setTab] = useState<ActiveTab>('dashboard');
  const [authMode, setAuthMode] = useState<'loading' | 'local_dev' | 'supabase'>('loading');
  const [signedInEmail, setSignedInEmail] = useState<string | null>(null);
  const [sessionVersion, setSessionVersion] = useState(0);

  const [emailInput, setEmailInput] = useState('patient@chikitsa.local');
  const [passwordInput, setPasswordInput] = useState('');
  const [authBusy, setAuthBusy] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const initSession = async () => {
      const sb = getSupabaseClient();
      if (sb) {
        const { data } = await sb.auth.getSession();
        if (active && data.session) {
          setAuthMode('supabase');
          setSignedInEmail(data.session.user.email ?? 'Signed in');
          setSessionVersion((v) => v + 1);
          return;
        }
      }

      try {
        const modeRes = await chikitsaApi.getAuthMode();
        if (!active) return;
        setAuthMode(modeRes.mode);

        if (modeRes.mode === 'local_dev') {
          const existing = getStoredLocalSession();
          if (existing) {
            setSignedInEmail(existing.email);
            setSessionVersion((v) => v + 1);
          } else {
            const created = await chikitsaApi.startLocalSession('patient@chikitsa.local');
            if (!active) return;
            setSignedInEmail(created.email);
            setSessionVersion((v) => v + 1);
          }
        }
      } catch {
        // Silent in offline unit tests (vitest) or when backend is unreachable
        if (active) {
          setAuthMode(sb ? 'supabase' : 'local_dev');
        }
      }
    };
    void initSession();
    return () => {
      active = false;
    };
  }, []);

  const handleLocalSignIn = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthBusy(true);
    setAuthError(null);
    try {
      const sess = await chikitsaApi.startLocalSession(emailInput.trim() || 'patient@chikitsa.local');
      setSignedInEmail(sess.email);
      setSessionVersion((v) => v + 1);
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : 'Unable to start local dev session.');
    } finally {
      setAuthBusy(false);
    }
  };

  const handleSupabaseSignIn = async (e: React.FormEvent) => {
    e.preventDefault();
    const sb = getSupabaseClient();
    if (!sb) return;
    setAuthBusy(true);
    setAuthError(null);
    try {
      const { data, error } = await sb.auth.signInWithPassword({
        email: emailInput.trim(),
        password: passwordInput,
      });
      if (error) throw error;
      setSignedInEmail(data.user?.email ?? emailInput.trim());
      setPasswordInput('');
      setSessionVersion((v) => v + 1);
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : 'Sign-in failed.');
    } finally {
      setAuthBusy(false);
    }
  };

  const handleSignOut = async () => {
    setStoredLocalSession(null);
    const sb = getSupabaseClient();
    if (sb) {
      await sb.auth.signOut();
    }
    setSignedInEmail(null);
    setSessionVersion((v) => v + 1);
  };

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
                ['doctor-brief', 'AI Doctor Brief'],
                ['hospital-reminders', 'Hospital Reminders'],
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

        {/* Session Status & Authentication Bar */}
        <div className="border-t border-slate-100 bg-slate-50">
          <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-2 px-4 py-2 text-xs text-slate-700">
            {signedInEmail ? (
              <>
                <span>
                  Signed in as <strong>{signedInEmail}</strong>
                  {authMode === 'local_dev' ? ' (Local Dev Mode)' : ''}
                </span>
                <div className="flex flex-wrap items-center gap-2">
                  {authMode === 'local_dev' && (
                    <form onSubmit={handleLocalSignIn} className="flex items-center gap-1.5">
                      <label htmlFor="switch-local-email" className="sr-only">
                        Local dev email
                      </label>
                      <input
                        id="switch-local-email"
                        type="email"
                        value={emailInput}
                        onChange={(e) => setEmailInput(e.target.value)}
                        className="rounded border border-slate-300 bg-white px-2 py-1 text-xs text-slate-900"
                      />
                      <button
                        type="submit"
                        disabled={authBusy}
                        className="rounded border border-slate-300 bg-white px-2 py-1 font-medium text-slate-800 hover:bg-slate-100 disabled:opacity-50"
                      >
                        Switch Account
                      </button>
                    </form>
                  )}
                  <button
                    type="button"
                    onClick={() => void handleSignOut()}
                    className="rounded border border-slate-300 bg-white px-2 py-1 font-medium text-slate-800 hover:bg-slate-100"
                  >
                    Sign Out
                  </button>
                </div>
              </>
            ) : authMode === 'local_dev' ? (
              <form onSubmit={handleLocalSignIn} className="flex flex-wrap items-center gap-2">
                <span>Local development mode ready:</span>
                <input
                  type="email"
                  aria-label="Local account email"
                  value={emailInput}
                  onChange={(e) => setEmailInput(e.target.value)}
                  className="rounded border border-slate-300 bg-white px-2 py-1 text-xs text-slate-900"
                />
                <button
                  type="submit"
                  disabled={authBusy}
                  className="rounded bg-emerald-700 px-3 py-1 font-medium text-white hover:bg-emerald-800 disabled:opacity-50"
                >
                  {authBusy ? 'Signing in…' : 'Start Local Dev Session'}
                </button>
              </form>
            ) : authMode === 'supabase' ? (
              <form onSubmit={handleSupabaseSignIn} className="flex flex-wrap items-center gap-2">
                <span>Sign in with Supabase Auth:</span>
                <input
                  type="email"
                  required
                  placeholder="Email"
                  value={emailInput}
                  onChange={(e) => setEmailInput(e.target.value)}
                  className="rounded border border-slate-300 bg-white px-2 py-1 text-xs text-slate-900"
                />
                <input
                  type="password"
                  required
                  placeholder="Password"
                  value={passwordInput}
                  onChange={(e) => setPasswordInput(e.target.value)}
                  className="rounded border border-slate-300 bg-white px-2 py-1 text-xs text-slate-900"
                />
                <button
                  type="submit"
                  disabled={authBusy}
                  className="rounded bg-emerald-700 px-3 py-1 font-medium text-white hover:bg-emerald-800 disabled:opacity-50"
                >
                  {authBusy ? 'Signing in…' : 'Sign In'}
                </button>
              </form>
            ) : (
              <span>Checking session status…</span>
            )}
            {authError && <span className="text-rose-800">{authError}</span>}
          </div>
        </div>
      </header>

      <main id="main-content" className="mx-auto max-w-5xl px-4 py-6">
        {tab === 'dashboard' && <DashboardPage key={`dash-${sessionVersion}`} />}
        {tab === 'doctor-brief' && <DoctorBriefPage key={`brief-${sessionVersion}`} />}
        {tab === 'hospital-reminders' && (
          <HospitalLocationRemindersPage key={`hosp-${sessionVersion}`} />
        )}
        {tab === 'privacy-controls' && <PrivacyControlsPage key={`priv-${sessionVersion}`} />}
        {tab === 'privacy' && <PrivacyPolicyPage />}
        {tab === 'terms' && <TermsOfUsePage />}
      </main>
    </div>
  );
};

export default App;
