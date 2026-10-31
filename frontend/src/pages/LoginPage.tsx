import { useState, type FormEvent } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { ApiError } from "../api/client";
import { useAuth } from "../auth/context";
import { Brand } from "../components/Layout";

export function LoginPage() {
  const { user, login, expired } = useAuth();
  const location = useLocation();
  const [token, setTokenValue] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const from = (location.state as { from?: string } | null)?.from;
  // Giriş başarılı olunca kullanıcı, yönlendirildiği korumalı sayfaya geri döner.
  if (user) return <Navigate to={from && from !== "/giris" ? from : "/"} replace />;

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    const t = token.trim();
    if (!t) {
      setError("Token gerekli.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await login(t);
      setTokenValue("");
    } catch (err) {
      setError(
        err instanceof ApiError && err.status === 401
          ? "Token geçersiz ya da kullanıcı pasif."
          : err instanceof ApiError && err.status === 0
            ? err.detail
            : "Giriş yapılamadı.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-navy-950 via-navy-900 to-navy-800 px-4">
      <div className="w-full max-w-md">
        <div className="mb-6 flex justify-center">
          <Brand />
        </div>
        <form onSubmit={onSubmit} className="rounded-2xl bg-white p-6 shadow-xl" autoComplete="off" noValidate>
          <h1 className="text-lg font-semibold text-navy-900">Giriş</h1>
          <p className="mt-1 text-sm text-slate-600">
            <code className="rounded bg-slate-100 px-1">python -m fincomplaint.api.cli create-user</code> komutunun verdiği
            erişim tokenını girin.
          </p>
          {expired && (
            <p role="status" className="mt-3 rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-900">
              Oturum kapandı (401). Lütfen yeniden giriş yapın.
            </p>
          )}
          <label htmlFor="token" className="mt-5 block text-sm font-medium text-slate-700">
            Erişim tokenı
          </label>
          <input
            id="token"
            name="token"
            type="password"
            autoComplete="off"
            spellCheck={false}
            value={token}
            onChange={(e) => setTokenValue(e.target.value)}
            className="mt-1.5 w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-sm outline-none focus:border-teal-500 focus:ring-2 focus:ring-teal-500/30"
          />
          {error && (
            <p role="alert" className="mt-2 text-sm text-rose-700">
              {error}
            </p>
          )}
          <button
            type="submit"
            disabled={busy}
            className="mt-5 w-full rounded-lg bg-navy-800 px-4 py-2.5 text-sm font-semibold text-white hover:bg-navy-900 disabled:bg-slate-400"
          >
            {busy ? "Doğrulanıyor…" : "Giriş yap"}
          </button>
          <p className="mt-4 text-xs leading-relaxed text-slate-500">
            Geliştirme ortamı: token yalnızca bu sekmenin belleğinde tutulur, tarayıcıya kaydedilmez ve sayfa
            yenilenince silinir. Üretimde gerçek kimlik doğrulama gerekir.
          </p>
        </form>
      </div>
    </div>
  );
}
