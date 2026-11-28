import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";
import { onSessionExpired, setToken, getToken } from "../auth/tokenStore";
import { BASE } from "../test/fixtures";
import { server } from "../test/server";
import { ApiError, apiRequest, errorMessage } from "./client";

describe("apiRequest", () => {
  it("tokenı yalnızca Authorization başlığında gönderir, URL'ye koymaz", async () => {
    let seen: { url: string; auth: string | null } | null = null;
    server.use(
      http.get(`${BASE}/queues/:p`, ({ request }) => {
        seen = { url: request.url, auth: request.headers.get("authorization") };
        return HttpResponse.json([]);
      }),
    );
    setToken("gizli-token-xyz");
    await apiRequest("/queues/Kredi kartı", { query: { include_completed: true, limit: 5 } });
    expect(seen!.auth).toBe("Bearer gizli-token-xyz");
    expect(seen!.url).not.toContain("gizli-token-xyz");
    expect(seen!.url).toContain("include_completed=true");
  });

  it("401 gelince oturumu kapatır ve token'ı siler", async () => {
    server.use(http.get(`${BASE}/queues`, () => HttpResponse.json({ detail: "geçersiz" }, { status: 401 })));
    setToken("eski");
    const spy = vi.fn();
    const off = onSessionExpired(spy);
    await expect(apiRequest("/queues")).rejects.toMatchObject({ status: 401 });
    expect(spy).toHaveBeenCalledOnce();
    expect(getToken()).toBeNull();
    off();
  });

  it("403 oturumu kapatmaz", async () => {
    server.use(http.get(`${BASE}/queues`, () => HttpResponse.json({ detail: "rol gerekli" }, { status: 403 })));
    setToken("t");
    const spy = vi.fn();
    const off = onSessionExpired(spy);
    const err = (await apiRequest("/queues").catch((e: unknown) => e)) as ApiError;
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(403);
    expect(errorMessage(err)).toContain("yetkiniz yok");
    expect(spy).not.toHaveBeenCalled();
    expect(getToken()).toBe("t");
    off();
  });

  it("Pydantic 422 hata listesini okunur metne çevirir", async () => {
    server.use(
      http.post(`${BASE}/analyze`, () =>
        HttpResponse.json({ detail: [{ loc: ["body", "narrative"], msg: "String should have at least 1 character" }] }, { status: 422 }),
      ),
    );
    const err = (await apiRequest("/analyze", { method: "POST", body: { narrative: "" } }).catch((e: unknown) => e)) as ApiError;
    expect(err.detail).toBe("String should have at least 1 character");
  });

  it("ağ hatasını status 0 olarak bildirir", async () => {
    server.use(http.get(`${BASE}/model/info`, () => HttpResponse.error()));
    const err = (await apiRequest("/model/info").catch((e: unknown) => e)) as ApiError;
    expect(err.status).toBe(0);
    expect(errorMessage(err)).toContain("Sunucuya ulaşılamadı");
  });
});
