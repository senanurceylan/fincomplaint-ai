import { useState, type ReactNode } from "react";
import { NavLink, Outlet } from "react-router-dom";
import type { Role } from "../api/types";
import { ROLE_LABELS, useAuth } from "../auth/context";

interface NavItem {
  to: string;
  label: string;
  roles: Role[];
  icon: ReactNode;
}

const icon = (d: string) => (
  <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth={1.8} aria-hidden>
    <path strokeLinecap="round" strokeLinejoin="round" d={d} />
  </svg>
);

const NAV: NavItem[] = [
  { to: "/", label: "Dashboard", roles: ["intake", "expert", "admin"], icon: icon("M4 13h6V4H4zM14 20h6v-9h-6zM4 20h6v-4H4zM14 8h6V4h-6z") },
  {
    to: "/analiz",
    label: "Şikâyet Analizi",
    roles: ["intake", "expert", "admin"],
    icon: icon("M5 4h10l4 4v12H5zM9 12h6M9 16h4"),
  },
  {
    to: "/inceleme",
    label: "Uzman İnceleme",
    roles: ["expert", "admin"],
    icon: icon("M9 12l2 2 4-4M12 3l7 3v6c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9V6z"),
  },
  {
    to: "/model",
    label: "Model İzleme",
    roles: ["intake", "expert", "admin"],
    icon: icon("M4 19V5M4 19h16M8 15l3-4 3 2 5-6"),
  },
];

export function Layout() {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const items = NAV.filter((n) => user && n.roles.includes(user.role));

  const nav = (
    <nav aria-label="Ana menü" className="space-y-1">
      {items.map((n) => (
        <NavLink
          key={n.to}
          to={n.to}
          end={n.to === "/"}
          onClick={() => setOpen(false)}
          className={({ isActive }) =>
            `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition ${
              isActive ? "bg-white/10 text-white ring-1 ring-teal-400/40" : "text-navy-100 hover:bg-white/5 hover:text-white"
            }`
          }
        >
          {n.icon}
          {n.label}
        </NavLink>
      ))}
    </nav>
  );

  return (
    <div className="min-h-screen lg:flex">
      <aside className="hidden w-64 shrink-0 flex-col bg-navy-900 px-4 py-5 lg:flex">
        <Brand />
        <div className="mt-8 flex-1">{nav}</div>
        <p className="px-2 text-[11px] leading-relaxed text-navy-200">
          Ürün kuyruğu ataması modelden, nihai sorun her zaman uzmandan gelir.
        </p>
      </aside>

      <div className="min-w-0 flex-1">
        <header className="sticky top-0 z-20 flex items-center justify-between gap-3 border-b border-slate-200 bg-white/90 px-4 py-3 backdrop-blur sm:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              className="rounded-md p-1.5 text-navy-800 ring-1 ring-slate-200 lg:hidden"
              aria-label="Menüyü aç"
              aria-expanded={open}
              onClick={() => setOpen((v) => !v)}
            >
              {icon("M4 7h16M4 12h16M4 17h16")}
            </button>
            <span className="text-sm font-semibold text-navy-900 lg:hidden">FinComplaint AI</span>
          </div>
          {user && (
            <div className="flex items-center gap-3">
              <div className="text-right">
                <p className="text-sm font-medium text-slate-800">{user.username}</p>
                <p className="text-xs text-teal-700">{ROLE_LABELS[user.role]}</p>
              </div>
              <button
                type="button"
                onClick={logout}
                className="rounded-lg px-3 py-1.5 text-sm text-slate-600 ring-1 ring-slate-200 hover:bg-slate-50"
              >
                Çıkış
              </button>
            </div>
          )}
        </header>
        {open && <div className="bg-navy-900 px-4 py-3 lg:hidden">{nav}</div>}
        <main className="mx-auto max-w-[1400px] px-4 py-6 sm:px-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}

export function Brand() {
  return (
    <div className="flex items-center gap-2.5 px-2">
      <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-teal-400/15 ring-1 ring-teal-300/40">
        <svg viewBox="0 0 32 32" className="h-6 w-6" aria-hidden>
          <path d="M9 22V10h10M9 16h7" stroke="#2dd4bf" strokeWidth="3" fill="none" strokeLinecap="round" />
          <circle cx="22" cy="21" r="3" fill="#2dd4bf" />
        </svg>
      </span>
      <div>
        <p className="text-sm font-semibold text-white">FinComplaint AI</p>
        <p className="text-[11px] text-navy-200">Şikâyet yönlendirme paneli</p>
      </div>
    </div>
  );
}

export function PageHeader({ title, description, children }: { title: string; description?: ReactNode; children?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-navy-900">{title}</h1>
        {description && <p className="mt-1 max-w-3xl text-sm text-slate-600">{description}</p>}
      </div>
      {children}
    </div>
  );
}
