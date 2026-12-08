import { useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import {
  Activity,
  BotMessageSquare,
  CalendarClock,
  HeartPulse,
  Menu,
  ShieldCheck,
  X,
} from 'lucide-react';
import { isMockModeEnabled } from '../services/apiClient';

interface NavItem {
  to: string;
  label: string;
  description: string;
  icon: typeof Activity;
  end?: boolean;
}

const healthIntelligenceNavItems: NavItem[] = [
  {
    to: '/health',
    label: 'Health Dashboard',
    description: 'Overview & key metrics',
    icon: Activity,
    end: true,
  },
  {
    to: '/health/timeline',
    label: 'Health Timeline',
    description: 'Chronological records',
    icon: CalendarClock,
  },
  {
    to: '/health/copilot',
    label: 'Personal Copilot',
    description: 'Record-grounded Q&A',
    icon: BotMessageSquare,
  },
];

export function AppLayout() {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const demoMode = isMockModeEnabled();

  const renderNavLinks = (onNavigate?: () => void) => (
    <nav aria-label="Primary health intelligence navigation" className="space-y-1">
      <p className="px-3 pb-1 text-xs font-semibold tracking-wider text-slate-400 uppercase">
        Longitudinal Memory
      </p>
      {healthIntelligenceNavItems.map((item) => {
        const Icon = item.icon;
        return (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.end}
            onClick={onNavigate}
            className={({ isActive }) =>
              `group flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition-colors ${
                isActive
                  ? 'bg-teal-50 font-semibold text-teal-800 ring-1 ring-teal-200/80'
                  : 'font-medium text-slate-600 hover:bg-slate-100 hover:text-slate-900'
              }`
            }
          >
            {({ isActive }) => (
              <>
                <Icon
                  className={`h-4 w-4 shrink-0 ${
                    isActive
                      ? 'text-teal-600'
                      : 'text-slate-400 group-hover:text-slate-600'
                  }`}
                  aria-hidden="true"
                />
                <div className="min-w-0">
                  <div className="truncate">{item.label}</div>
                  <div
                    className={`truncate text-xs ${
                      isActive ? 'text-teal-700/80' : 'text-slate-400'
                    }`}
                  >
                    {item.description}
                  </div>
                </div>
              </>
            )}
          </NavLink>
        );
      })}
    </nav>
  );

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 lg:flex">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:flex lg:w-68 lg:shrink-0 lg:flex-col lg:border-r lg:border-slate-200 lg:bg-white">
        <div className="flex h-16 items-center gap-2.5 border-b border-slate-200 px-5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-teal-600 text-white">
            <HeartPulse className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <div className="text-base font-semibold tracking-tight text-slate-900">
              Chikitsa
            </div>
            <div className="text-xs text-slate-500">
              Health Intelligence
            </div>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto px-3 py-5">
          {renderNavLinks()}
        </div>

        <div className="border-t border-slate-200 p-4">
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
            <div className="flex items-center gap-2 text-xs font-semibold text-slate-700">
              <ShieldCheck className="h-4 w-4 text-teal-600" aria-hidden="true" />
              <span>Stages 7–8 Module</span>
            </div>
            <p className="mt-1 text-xs leading-relaxed text-slate-500">
              {demoMode
                ? 'Demo mode active. Sample records are labelled and never represent real patients.'
                : 'Connected to verified backend API.'}
            </p>
          </div>
        </div>
      </aside>

      {/* Mobile Header */}
      <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-slate-200 bg-white px-4 lg:hidden">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-teal-600 text-white">
            <HeartPulse className="h-4 w-4" aria-hidden="true" />
          </div>
          <span className="text-sm font-semibold text-slate-900">Chikitsa</span>
        </div>
        <button
          type="button"
          onClick={() => setMobileMenuOpen((prev) => !prev)}
          aria-expanded={mobileMenuOpen}
          aria-label={mobileMenuOpen ? 'Close navigation menu' : 'Open navigation menu'}
          className="inline-flex items-center justify-center rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-50"
        >
          {mobileMenuOpen ? (
            <X className="h-5 w-5" aria-hidden="true" />
          ) : (
            <Menu className="h-5 w-5" aria-hidden="true" />
          )}
        </button>
      </header>

      {/* Mobile Drawer */}
      {mobileMenuOpen ? (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div
            className="fixed inset-0 bg-slate-900/30"
            onClick={() => setMobileMenuOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-50 flex h-full w-72 max-w-[85vw] flex-col bg-white shadow-xl">
            <div className="flex h-14 items-center justify-between border-b border-slate-200 px-4">
              <div className="flex items-center gap-2">
                <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-teal-600 text-white">
                  <HeartPulse className="h-4 w-4" aria-hidden="true" />
                </div>
                <span className="text-sm font-semibold text-slate-900">
                  Chikitsa
                </span>
              </div>
              <button
                type="button"
                onClick={() => setMobileMenuOpen(false)}
                aria-label="Close navigation menu"
                className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"
              >
                <X className="h-5 w-5" aria-hidden="true" />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto px-3 py-4">
              {renderNavLinks(() => setMobileMenuOpen(false))}
            </div>
          </aside>
        </div>
      ) : null}

      {/* Main Content */}
      <main className="min-w-0 flex-1">
        <div className="mx-auto max-w-6xl px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
