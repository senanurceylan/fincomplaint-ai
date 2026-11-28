import type { ReactNode } from "react";
import { ApiError, errorMessage } from "../api/client";
import type { Role } from "../api/types";
import { ROLE_LABELS } from "../auth/context";

export function Spinner({ label = "Yükleniyor…" }: { label?: string }) {
  return (
    <div role="status" className="flex items-center gap-2 py-6 text-sm text-slate-500">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-teal-500 border-t-transparent" aria-hidden />
      {label}
    </div>
  );
}

export function ErrorBox({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const forbidden = error instanceof ApiError && error.status === 403;
  return (
    <div
      role="alert"
      className={`rounded-lg border px-4 py-3 text-sm ${
        forbidden ? "border-amber-300 bg-amber-50 text-amber-900" : "border-rose-200 bg-rose-50 text-rose-800"
      }`}
    >
      <p>{errorMessage(error)}</p>
      {onRetry && (
        <button type="button" onClick={onRetry} className="mt-2 font-medium underline underline-offset-2">
          Yeniden dene
        </button>
      )}
    </div>
  );
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="rounded-lg border border-dashed border-slate-300 bg-white px-4 py-8 text-center">
      <p className="font-medium text-slate-700">{title}</p>
      {children && <div className="mt-1 text-sm text-slate-500">{children}</div>}
    </div>
  );
}

export function ForbiddenNotice({ roles }: { roles: Role[] }) {
  return (
    <div role="alert" className="mx-auto max-w-xl rounded-xl border border-amber-300 bg-amber-50 p-6 text-amber-900">
      <h1 className="text-lg font-semibold">Bu ekran için yetkiniz yok</h1>
      <p className="mt-2 text-sm">
        Gerekli rol: {roles.map((r) => ROLE_LABELS[r]).join(" ya da ")}. Yetki kontrolü backend tarafından da yapılır.
      </p>
    </div>
  );
}
