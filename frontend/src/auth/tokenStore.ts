// Erişim tokenı YALNIZCA bu modülün belleğinde tutulur.
// localStorage/sessionStorage/çerez/URL kullanılmaz; sayfa yenilenince oturum kapanır (geliştirme ortamı tasarımı).
// Üretimde gerçek kimlik doğrulama (OIDC + HttpOnly, Secure, SameSite çerezli oturum) gerekir: docs/FRONTEND_KURULUM.md.

let token: string | null = null;
const listeners = new Set<() => void>();

export function getToken(): string | null {
  return token;
}

export function setToken(value: string | null): void {
  token = value;
}

/** Herhangi bir istek 401 aldığında çağrılır: token silinir ve oturum dinleyicileri haberdar edilir. */
export function expireSession(): void {
  token = null;
  listeners.forEach((fn) => fn());
}

export function onSessionExpired(fn: () => void): () => void {
  listeners.add(fn);
  return () => listeners.delete(fn);
}
