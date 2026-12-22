import { useState } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import {
  Activity,
  BotMessageSquare,
  CalendarClock,
  FileUp,
  FolderOpen,
  GitCompareArrows,
  HeartPulse,
  LineChart,
  LogOut,
  Menu,
  ShieldCheck,
  UserCheck,
  Users,
  X,
} from 'lucide-react';
import { useAuth } from '../auth';
import {
  ActiveProfileProvider,
  formatProfileDemographics,
  formatRelationshipLabel,
  useActiveProfile,
} from '../modules/health-intelligence/context/ActiveProfileContext';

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
    description: 'Summary & recent records',
    icon: Activity,
    end: true,
  },
  {
    to: '/health/documents/new',
    label: 'Upload Document',
    description: 'Upload PDF or image reports',
    icon: FileUp,
  },
  {
    to: '/health/documents',
    label: 'Document Library',
    description: 'Uploaded files & statuses',
    icon: FolderOpen,
  },
  {
    to: '/health/timeline',
    label: 'Health Timeline',
    description: 'Chronological reports',
    icon: CalendarClock,
  },
  {
    to: '/health/comparison',
    label: 'Report Comparison',
    description: 'Previous vs. latest',
    icon: GitCompareArrows,
  },
  {
    to: '/health/trends',
    label: 'Health Trends',
    description: 'Historical charts',
    icon: LineChart,
  },
  {
    to: '/health/copilot',
    label: 'Personal Copilot',
    description: 'Q&A & chat history',
    icon: BotMessageSquare,
  },
  {
    to: '/health/profiles',
    label: 'Family Members',
    description: 'Manage member profiles',
    icon: Users,
  },
];

function AppLayoutShell() {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const {
    profiles,
    activeProfileId,
    activeProfile,
    setActiveProfileId,
  } = useActiveProfile();

  const fullName =
    typeof user?.user_metadata?.full_name === 'string' &&
    user.user_metadata.full_name.trim()
      ? user.user_metadata.full_name.trim()
      : null;

  const handleLogout = async () => {
    if (signingOut) return;
    setSigningOut(true);
    try {
      await logout();
      setMobileMenuOpen(false);
      navigate('/login', { replace: true });
    } finally {
      setSigningOut(false);
    }
  };

  const renderProfileSwitcher = (onNavigate?: () => void) => (
    <div className="mb-4 rounded-xl border border-[#D4E4DC] bg-[#F7F8F4] p-3">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-semibold tracking-wider text-[#52645C] uppercase">
          Active Profile
        </span>
        <NavLink
          to="/health/profiles"
          onClick={onNavigate}
          className="text-[11px] font-semibold text-[#3F806F] hover:underline"
        >
          Manage
        </NavLink>
      </div>
      {profiles.length > 0 ? (
        <div className="mt-2 space-y-1.5">
          <select
            aria-label="Switch active family health profile"
            value={activeProfileId}
            onChange={(event) => {
              setActiveProfileId(event.target.value);
              onNavigate?.();
            }}
            className="w-full rounded-lg border border-[#D8E0DA] bg-white px-2.5 py-1.5 text-xs font-semibold text-[#283A35] focus:border-[#3F806F] focus:outline-none"
          >
            {profiles.map((profile) => (
              <option key={profile.id} value={profile.id}>
                {profile.full_name} ({formatRelationshipLabel(profile.relationship)})
              </option>
            ))}
          </select>
          {activeProfile ? (
            <p className="truncate text-[11px] text-[#78847E]">
              {formatProfileDemographics(activeProfile)}
            </p>
          ) : null}
        </div>
      ) : (
        <NavLink
          to="/health/profiles"
          onClick={onNavigate}
          className="mt-1.5 block text-xs font-medium text-[#3F806F] hover:underline"
        >
          + Add family health profile
        </NavLink>
      )}
    </div>
  );

  const renderNavLinks = (onNavigate?: () => void) => (
    <nav aria-label="Health intelligence navigation" className="space-y-1">
      {renderProfileSwitcher(onNavigate)}
      <p className="px-3 pb-1 text-xs font-semibold tracking-wider text-[#78847E] uppercase">
        Health Memory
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
                  ? 'bg-[#E5EEE7] font-semibold text-[#283A35] ring-1 ring-[#D4E4DC]'
                  : 'font-medium text-[#78847E] hover:bg-[#F7F8F4] hover:text-[#283A35]'
              }`
            }
          >
            {({ isActive }) => (
              <>
                <Icon
                  className={`h-4 w-4 shrink-0 ${
                    isActive
                      ? 'text-[#3F806F]'
                      : 'text-[#78847E] group-hover:text-[#3F806F]'
                  }`}
                  aria-hidden="true"
                />
                <div className="min-w-0">
                  <div className="truncate">{item.label}</div>
                  <div className="truncate text-xs text-[#78847E]">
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

  const renderAccountFooter = () => (
    <div className="space-y-3 border-t border-[#E5E9E5] p-4">
      <div className="rounded-lg border border-[#D4E4DC] bg-[#F7F8F4] p-3">
        <div className="flex items-center gap-2 text-xs font-semibold text-[#283A35]">
          <UserCheck className="h-4 w-4 shrink-0 text-[#3F806F]" aria-hidden="true" />
          <span className="truncate">{fullName || user?.email || 'Signed in'}</span>
        </div>
        {fullName && user?.email ? (
          <p className="mt-0.5 truncate text-xs text-[#78847E]">{user.email}</p>
        ) : null}
        <div className="mt-2 flex items-center gap-1.5 text-[11px] text-[#78847E]">
          <ShieldCheck className="h-3.5 w-3.5 shrink-0 text-[#3F806F]" aria-hidden="true" />
          <span>Verified Records Only</span>
        </div>
      </div>

      <button
        type="button"
        onClick={() => void handleLogout()}
        disabled={signingOut}
        className="inline-flex w-full items-center justify-center gap-2 rounded-lg border border-[#E5E9E5] bg-[#FFFFFF] px-3 py-2 text-sm font-medium text-[#283A35] transition-colors hover:border-[#D4E4DC] hover:bg-[#E5EEE7] disabled:opacity-50"
      >
        <LogOut className="h-4 w-4 text-[#3F806F]" aria-hidden="true" />
        {signingOut ? 'Signing out...' : 'Sign Out'}
      </button>
    </div>
  );

  return (
    <div className="min-h-screen bg-[#F7F8F4] text-[#283A35] lg:flex">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:flex lg:w-72 lg:shrink-0 lg:flex-col lg:border-r lg:border-[#E5E9E5] lg:bg-[#FFFFFF]">
        <div className="flex h-16 items-center gap-3 border-b border-[#E5E9E5] px-5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#3F806F] text-white">
            <HeartPulse className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <div className="text-base font-semibold tracking-tight text-[#283A35]">
              Chikitsa
            </div>
            <div className="text-xs text-[#78847E]">
              Longitudinal Health Memory
            </div>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto px-3 py-5">
          {renderNavLinks()}
        </div>

        {renderAccountFooter()}
      </aside>

      {/* Mobile Header */}
      <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-[#E5E9E5] bg-[#FFFFFF] px-4 lg:hidden">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#3F806F] text-white">
            <HeartPulse className="h-4 w-4" aria-hidden="true" />
          </div>
          <span className="text-sm font-semibold text-[#283A35]">Chikitsa</span>
        </div>
        <button
          type="button"
          onClick={() => setMobileMenuOpen((prev) => !prev)}
          aria-expanded={mobileMenuOpen}
          aria-label={mobileMenuOpen ? 'Close navigation menu' : 'Open navigation menu'}
          className="inline-flex items-center justify-center rounded-lg border border-[#E5E9E5] p-2 text-[#283A35] hover:bg-[#F7F8F4]"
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
            className="fixed inset-0 bg-[#283A35]/30"
            onClick={() => setMobileMenuOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-50 flex h-full w-72 max-w-[85vw] flex-col bg-[#FFFFFF] shadow-xl">
            <div className="flex h-14 items-center justify-between border-b border-[#E5E9E5] px-4">
              <div className="flex items-center gap-2">
                <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#3F806F] text-white">
                  <HeartPulse className="h-4 w-4" aria-hidden="true" />
                </div>
                <span className="text-sm font-semibold text-[#283A35]">
                  Chikitsa
                </span>
              </div>
              <button
                type="button"
                onClick={() => setMobileMenuOpen(false)}
                aria-label="Close navigation menu"
                className="rounded-lg p-1.5 text-[#78847E] hover:bg-[#F7F8F4]"
              >
                <X className="h-5 w-5" aria-hidden="true" />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto px-3 py-4">
              {renderNavLinks(() => setMobileMenuOpen(false))}
            </div>
            {renderAccountFooter()}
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

export function AppLayout() {
  return (
    <ActiveProfileProvider>
      <AppLayoutShell />
    </ActiveProfileProvider>
  );
}
