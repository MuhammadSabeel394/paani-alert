import React, { useState } from 'react';
import { Link, NavLink, useNavigate } from 'react-router-dom';
import {
  BarChart3,
  Bot,
  Camera,
  Droplets,
  Home,
  LogIn,
  LogOut,
  MapPin,
  Menu,
  SearchCheck,
  ShieldCheck,
  Truck,
  ListOrdered,
  X,
  Info,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';

const NAV_ITEMS = [
  { to: '/', label: 'Dashboard', icon: Home },
  { to: '/report', label: 'Report Issue', icon: Camera },
  { to: '/map', label: 'Incident Map', icon: MapPin },
  { to: '/track', label: 'Track Complaint', icon: SearchCheck },
  { to: '/request-tanker', label: 'Request Tanker', icon: Truck },
  { to: '/tanker-queue', label: 'Tanker Queue', icon: ListOrdered },
  { to: '/assistant', label: 'AI Assistant', icon: Bot },
  { to: '/analytics', label: 'Analytics', icon: BarChart3 },
  { to: '/admin', label: 'Admin Panel', icon: ShieldCheck },
];

export const Layout: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, logout, health } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate('/');
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      {/* Top Civic Bar */}
      <header className="sticky top-0 z-40 border-b border-civic-800/15 bg-white/95 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-[1440px] items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileOpen(!mobileOpen)}
              className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 lg:hidden"
              aria-label="Toggle menu"
            >
              {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
            <Link to="/" className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-civic-900 to-sky-500 text-white shadow-sm">
                <Droplets className="h-5 w-5" />
              </div>
              <div className="leading-tight">
                <div className="text-base font-extrabold tracking-tight text-civic-900">
                  PAANI <span className="text-sky-600">ALERT</span>
                </div>
                <div className="hidden text-[10px] font-medium text-slate-500 sm:block">
                  Every Drop Matters. Every Report Counts.
                </div>
              </div>
            </Link>
          </div>

          <div className="flex items-center gap-2">
            {/* Gemini Vision Status Pill */}
            {(() => {
              const label = health?.gemini_label || (health?.gemini_live ? 'Online' : health?.gemini_configured ? 'Temporarily Unavailable' : 'Not Configured');
              const isOnline = Boolean(health?.gemini_live);
              const isQuota = health?.gemini_status === 'quota_exceeded';
              const badgeClass = isOnline
                ? 'border-blue-200 bg-blue-50 text-blue-700'
                : isQuota
                ? 'border-amber-200 bg-amber-50 text-amber-800'
                : 'border-rose-200 bg-rose-50 text-rose-700';
              const dotClass = isOnline ? 'bg-blue-600' : isQuota ? 'bg-amber-500' : 'bg-rose-500';
              return (
                <div
                  className={`hidden items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-semibold md:flex ${badgeClass}`}
                  title={
                    isOnline
                      ? `Gemini Vision (${health?.gemini_model}) online`
                      : health?.gemini_error || 'Gemini Vision unavailable'
                  }
                >
                  <span className={`h-2 w-2 rounded-full ${dotClass}`} />
                  Gemini: {label}
                </div>
              );
            })()}

            {/* Groq Text AI Status Pill */}
            {health && (
              <div
                className={`hidden items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-semibold xl:flex ${
                  health.groq_live
                    ? 'border-violet-200 bg-violet-50 text-violet-800'
                    : 'border-slate-200 bg-slate-100 text-slate-600'
                }`}
                title={
                  health.groq_live
                    ? `Groq Text AI (${health.groq_model}) online — text tasks only`
                    : health.groq_error || 'Groq Text AI unavailable'
                }
              >
                <span
                  className={`h-2 w-2 rounded-full ${health.groq_live ? 'bg-violet-600' : 'bg-slate-400'}`}
                />
                Groq Text: {health.groq_label || (health.groq_live ? 'Online' : 'Unavailable')}
              </div>
            )}

            {user ? (
              <div className="flex items-center gap-2">
                <div className="hidden text-right sm:block">
                  <div className="text-xs font-semibold text-slate-800">{user.full_name}</div>
                  <div className="text-[10px] font-bold uppercase text-sky-700">{user.role}</div>
                </div>
                <button
                  onClick={handleLogout}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                >
                  <LogOut className="h-3.5 w-3.5" />
                  Sign out
                </button>
              </div>
            ) : (
              <Link
                to="/login"
                className="inline-flex items-center gap-1.5 rounded-lg bg-civic-900 px-3.5 py-1.5 text-xs font-semibold text-white shadow-sm hover:bg-civic-800"
              >
                <LogIn className="h-3.5 w-3.5" />
                Sign in
              </Link>
            )}
          </div>
        </div>

        {/* Evaluation Banner */}
        <div className="border-t border-sky-100 bg-sky-50/90 px-3 py-1 text-center text-[10.5px] font-medium leading-snug text-civic-900 sm:text-[11px]">
          <span className="inline-flex flex-wrap items-center justify-center gap-1">
            <Info className="h-3.5 w-3.5 shrink-0 text-sky-600" />
            <span>
              <strong>Mode:</strong> {health?.active_analysis_mode || 'Checking…'} · Seeded records labeled{' '}
              <strong>DEMO</strong>.
              {health && !health.gemini_live && health.gemini_error
                ? ` Gemini Vision: ${health.gemini_label} (${health.gemini_error})`
                : ''}
            </span>
          </span>
        </div>
      </header>

      <div className="mx-auto flex max-w-[1440px]">
        {/* Desktop Sidebar */}
        <aside className="sticky top-[96px] hidden h-[calc(100vh-96px)] w-60 shrink-0 border-r border-slate-200 bg-white p-3 lg:block">
          <nav className="space-y-1">
            {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                end={to === '/'}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition ${
                    isActive
                      ? 'bg-civic-900 text-white shadow-sm'
                      : 'text-slate-600 hover:bg-sky-50 hover:text-civic-900'
                  }`
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{label}</span>
              </NavLink>
            ))}
          </nav>

          <div className="mt-6 rounded-xl border border-sky-100 bg-gradient-to-br from-sky-50 to-white p-3.5">
            <div className="text-[11px] font-bold uppercase tracking-wider text-civic-900">
              Karachi Civic Focus
            </div>
            <p className="mt-1 text-xs leading-relaxed text-slate-600">
              Report leaks in English, Urdu, or Roman Urdu. All map locations apply privacy masking on public views.
            </p>
            <div className="mt-2 text-[10px] font-medium text-slate-400">
              DB: {health?.database_dialect || 'loading…'}
              {health?.postgis_enabled ? ' + PostGIS' : ''}
            </div>
          </div>
        </aside>

        {/* Mobile Drawer */}
        {mobileOpen && (
          <div className="fixed inset-0 z-50 bg-slate-900/40 lg:hidden" onClick={() => setMobileOpen(false)}>
            <aside
              className="h-full w-68 bg-white p-4 shadow-xl"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="mb-4 flex items-center justify-between">
                <span className="text-base font-extrabold text-civic-900">PAANI ALERT</span>
                <button onClick={() => setMobileOpen(false)} className="rounded-lg p-1.5 hover:bg-slate-100">
                  <X className="h-5 w-5" />
                </button>
              </div>
              <nav className="space-y-1">
                {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
                  <NavLink
                    key={to}
                    to={to}
                    end={to === '/'}
                    onClick={() => setMobileOpen(false)}
                    className={({ isActive }) =>
                      `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium ${
                        isActive ? 'bg-civic-900 text-white' : 'text-slate-700 hover:bg-sky-50'
                      }`
                    }
                  >
                    <Icon className="h-4 w-4" />
                    <span>{label}</span>
                  </NavLink>
                ))}
              </nav>
            </aside>
          </div>
        )}

        {/* Main Content */}
        <main className="min-w-0 flex-1 px-4 pb-8 pt-6 sm:p-6 lg:p-8">{children}</main>
      </div>
    </div>
  );
};
