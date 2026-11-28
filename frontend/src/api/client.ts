import { expireSession, getToken } from "../auth/tokenStore";

export const API_BASE: string = import.meta.env.VITE_API_BASE ?? "/api";

export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

function detailFrom(body: unknown, status: number): string {
  if (body && typeof body === "object" && "detail" in body) {
    const d = (body as { detail: unknown }).detail;
    if (typeof d === "string") return d;
    // FastAPI/Pydantic doğrulama hatası: [{loc, msg, ...}]
    if (Array.isArray(d)) {
      return d
        .map((e) => (e && typeof e === "object" && "msg" in e ? String((e as { msg: unknown }).msg) : ""))
        .filter(Boolean)
        .join("; ");
    }
  }
  return `HTTP ${status}`;
}

export interface RequestOptions {
  method?: "GET" | "POST";
  body?: unknown;
  query?: Record<string, string | number | boolean | undefined | null>;
  /** Giriş sırasında, henüz saklanmamış tokenı denemek için */
  token?: string;
  signal?: AbortSignal;
}

/**
 * Tek HTTP giriş noktası. Token yalnızca Authorization başlığına konur; URL'ye ya da loga yazılmaz.
 * 401 gelirse oturum kapatılır (geçersiz/pasif token). 403 yetki hatasıdır, oturumu kapatmaz.
 */
export async function apiRequest<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(opts.query ?? {})) {
    if (v !== undefined && v !== null) params.set(k, String(v));
  }
  const qs = params.toString();
  const url = `${API_BASE}${path}${qs ? `?${qs}` : ""}`;
  const headers: Record<string, string> = { Accept: "application/json" };
  const token = opts.token ?? getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";

  let res: Response;
  try {
    res = await fetch(url, {
      method: opts.method ?? "GET",
      headers,
      body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
      signal: opts.signal,
      credentials: "omit",
      cache: "no-store",
    });
  } catch (e) {
    if ((e as Error)?.name === "AbortError") throw e;
    throw new ApiError(0, "Sunucuya ulaşılamadı. Backend çalışıyor mu?");
  }

  const text = await res.text();
  let body: unknown = null;
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      body = null;
    }
  }
  if (!res.ok) {
    if (res.status === 401 && !opts.token) expireSession();
    throw new ApiError(res.status, detailFrom(body, res.status));
  }
  return body as T;
}

export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) {
    switch (err.status) {
      case 0:
        return err.detail;
      case 401:
        return "Oturum geçersiz ya da süresi doldu. Lütfen yeniden giriş yapın.";
      case 403:
        return `Bu işlem için yetkiniz yok (${err.detail}).`;
      case 404:
        return `Bulunamadı: ${err.detail}`;
      case 409:
        return `İşlem iş akışıyla çakışıyor: ${err.detail}`;
      case 422:
        return `Geçersiz istek: ${err.detail}`;
      default:
        return `Sunucu hatası (${err.status}): ${err.detail}`;
    }
  }
  return "Beklenmeyen bir hata oluştu.";
}
