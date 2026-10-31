import type { ButtonHTMLAttributes, ReactNode } from "react";
import type { ComplaintStatus, ProductDecision } from "../api/types";
import { DECISION_LABELS, STATUS_LABELS } from "../lib/format";

export function Card({
  title,
  action,
  children,
  className = "",
  subtitle,
}: {
  title?: ReactNode;
  subtitle?: ReactNode;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`rounded-xl border border-slate-200 bg-white shadow-sm ${className}`}>
      {(title || action) && (
        <header className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-100 px-5 py-3.5">
          <div>
            {title && <h2 className="font-semibold text-navy-900">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-xs text-slate-500">{subtitle}</p>}
          </div>
          {action}
        </header>
      )}
      <div className="p-5">{children}</div>
    </section>
  );
}

export function Stat({
  label,
  value,
  hint,
  tone = "navy",
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  tone?: "navy" | "teal" | "amber" | "rose" | "slate";
}) {
  const tones = {
    navy: "text-navy-900",
    teal: "text-teal-700",
    amber: "text-amber-700",
    rose: "text-rose-700",
    slate: "text-slate-700",
  };
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</p>
      <p className={`mt-1.5 text-2xl font-semibold tabular-nums ${tones[tone]}`}>{value}</p>
      {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
    </div>
  );
}

const STATUS_STYLES: Record<ComplaintStatus, string> = {
  NEEDS_PRODUCT_REVIEW: "bg-amber-50 text-amber-800 ring-amber-200",
  NEEDS_ISSUE_REVIEW: "bg-sky-50 text-sky-800 ring-sky-200",
  COMPLETED: "bg-emerald-50 text-emerald-800 ring-emerald-200",
};

export function StatusBadge({ status }: { status: ComplaintStatus }) {
  return (
    <span className={`inline-flex rounded-full px-2 py-0.5 text-xs font-medium ring-1 ${STATUS_STYLES[status]}`}>
      {STATUS_LABELS[status]}
    </span>
  );
}

export function DecisionBadge({ decision }: { decision: ProductDecision }) {
  const auto = decision === "AUTO_ASSIGN_PRODUCT_QUEUE";
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-xs font-semibold ring-1 ${
        auto ? "bg-teal-50 text-teal-800 ring-teal-200" : "bg-amber-50 text-amber-800 ring-amber-200"
      }`}
    >
      <span className="font-mono text-[10px] opacity-70">{decision}</span>
      {DECISION_LABELS[decision]}
    </span>
  );
}

export function Badge({ children, tone = "slate" }: { children: ReactNode; tone?: "slate" | "teal" | "navy" | "rose" }) {
  const t = {
    slate: "bg-slate-100 text-slate-700",
    teal: "bg-teal-50 text-teal-800",
    navy: "bg-navy-50 text-navy-800",
    rose: "bg-rose-50 text-rose-800",
  }[tone];
  return <span className={`inline-flex rounded px-1.5 py-0.5 text-xs font-medium ${t}`}>{children}</span>;
}

export function Button({
  variant = "primary",
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "danger" | "ghost" }) {
  const v = {
    primary: "bg-navy-800 text-white hover:bg-navy-900 disabled:bg-slate-300",
    secondary: "bg-white text-navy-800 ring-1 ring-slate-300 hover:bg-slate-50 disabled:text-slate-400",
    danger: "bg-teal-600 text-white hover:bg-teal-700 disabled:bg-slate-300",
    ghost: "text-navy-700 hover:bg-slate-100 disabled:text-slate-400",
  }[variant];
  return (
    <button
      type="button"
      className={`inline-flex items-center justify-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-500 disabled:cursor-not-allowed ${v} ${className}`}
      {...props}
    />
  );
}

/** Kalibre ürün güveni çubuğu, eşik işaretiyle. Yalnızca ÜRÜN güveni için kullanılır. */
export function ConfidenceBar({ value, threshold }: { value: number; threshold: number }) {
  const above = value >= threshold;
  return (
    <div className="relative h-2.5 w-full rounded-full bg-slate-100" aria-hidden>
      <div
        className={`h-full rounded-full ${above ? "bg-teal-500" : "bg-amber-400"}`}
        style={{ width: `${Math.min(100, Math.max(0, value * 100))}%` }}
      />
      <div className="absolute -top-1 h-4.5 w-0.5 bg-navy-900" style={{ left: `${threshold * 100}%` }} />
    </div>
  );
}
