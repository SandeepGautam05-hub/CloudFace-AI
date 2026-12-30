import React from 'react';
import {
  Camera,
  LayoutDashboard,
  LogIn,
  LogOut,
  ScanFace,
  ShieldCheck,
  Sparkles,
  User as UserIcon,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';

export default function Navbar({ activePage, onNavigate, onOpenAuth, hasResults, health }) {
  const { user, logout } = useAuth();

  const navItems = [
    { id: 'home', label: 'Overview', icon: Sparkles },
    { id: 'capture', label: 'Face Search', icon: Camera },
    ...(hasResults ? [{ id: 'results', label: 'Results', icon: ScanFace }] : []),
    ...(user?.role === 'admin'
      ? [{ id: 'admin', label: 'Admin Console', icon: LayoutDashboard }]
      : []),
  ];

  return (
    <header className="sticky top-0 z-40 border-b border-slate-200/80 bg-white/85 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
        {/* Brand */}
        <button
          onClick={() => onNavigate('home')}
          className="group flex shrink-0 items-center gap-2.5 whitespace-nowrap text-left focus:outline-none"
        >
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-600 to-blue-600 text-white shadow-sm shadow-indigo-200 transition group-hover:scale-105">
            <ScanFace className="h-5 w-5" />
          </div>
          <div className="leading-tight">
            <div className="flex items-center gap-1.5 text-sm font-bold tracking-tight text-slate-900">
              CloudFace <span className="text-indigo-600">AI</span>
            </div>
            <div className="text-[11px] font-medium text-slate-500">
              Secure Photo Retrieval
            </div>
          </div>
        </button>

        {/* Nav Links */}
        <nav className="hidden shrink-0 items-center gap-1 md:flex">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = activePage === item.id;
            return (
              <button
                key={item.id}
                onClick={() => onNavigate(item.id)}
                className={`flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-2 text-sm font-medium transition ${
                  active
                    ? 'bg-indigo-50 text-indigo-700'
                    : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                }`}
              >
                <Icon className="h-4 w-4" />
                {item.label}
              </button>
            );
          })}
        </nav>

        {/* Right Actions */}
        <div className="flex shrink-0 items-center gap-2.5 whitespace-nowrap">
          {health && (
            <div
              className="hidden shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] font-medium text-slate-600 xl:flex"
              title={`Engine: ${health.model_name || 'Loading'} | Vector DB: ${health.vector_backend} | Storage: ${health.storage_backend}`}
            >
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  health.model_ready ? 'bg-emerald-500' : 'bg-amber-400 animate-pulse'
                }`}
              />
              {health.model_ready ? 'ArcFace Ready' : 'Model Warming'}
            </div>
          )}

          {user ? (
            <div className="flex items-center gap-2">
              <div className="hidden items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 sm:flex">
                <div className="flex h-6 w-6 items-center justify-center rounded-full bg-indigo-100 text-indigo-700">
                  {user.role === 'admin' ? (
                    <ShieldCheck className="h-3.5 w-3.5" />
                  ) : (
                    <UserIcon className="h-3.5 w-3.5" />
                  )}
                </div>
                <div className="leading-none">
                  <div className="text-xs font-semibold text-slate-800">{user.full_name}</div>
                  <div className="text-[10px] uppercase tracking-wider text-slate-500">
                    {user.role}
                  </div>
                </div>
              </div>
              <button
                onClick={logout}
                className="flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-50"
                title="Sign out"
              >
                <LogOut className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Sign Out</span>
              </button>
            </div>
          ) : (
            <button
              onClick={onOpenAuth}
              className="flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-slate-800"
            >
              <LogIn className="h-3.5 w-3.5" />
              Sign In
            </button>
          )}
        </div>
      </div>

      {/* Mobile Nav */}
      <div className="flex gap-1 overflow-x-auto border-t border-slate-100 px-3 py-2 md:hidden">
        {navItems.map((item) => {
          const Icon = item.icon;
          const active = activePage === item.id;
          return (
            <button
              key={item.id}
              onClick={() => onNavigate(item.id)}
              className={`flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                active
                  ? 'bg-indigo-50 text-indigo-700'
                  : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {item.label}
            </button>
          );
        })}
      </div>
    </header>
  );
}
