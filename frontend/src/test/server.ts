import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { analysis, BASE, counts, history, modelInfo, USERS } from "./fixtures";

/** Authorization başlığını backend gibi denetler: yoksa/yanlışsa 401. */
export function userOf(request: Request) {
  const h = request.headers.get("authorization") ?? "";
  return h.startsWith("Bearer ") ? USERS[h.slice(7)] : undefined;
}
const unauthorized = () => HttpResponse.json({ detail: "Bearer token gerekli" }, { status: 401 });
const forbidden = (roles: string) =>
  HttpResponse.json({ detail: `bu işlem için rol gerekli: ${roles}` }, { status: 403 });

export const defaultHandlers = [
  http.get(`${BASE}/me`, ({ request }) => {
    const u = userOf(request);
    return u ? HttpResponse.json(u) : HttpResponse.json({ detail: "geçersiz ya da pasif token" }, { status: 401 });
  }),
  http.get(`${BASE}/model/info`, ({ request }) => (userOf(request) ? HttpResponse.json(modelInfo) : unauthorized())),
  http.post(`${BASE}/analyze`, ({ request }) => (userOf(request) ? HttpResponse.json(analysis) : unauthorized())),
  http.get(`${BASE}/queues`, ({ request }) => {
    const u = userOf(request);
    if (!u) return unauthorized();
    return u.role === "intake" ? forbidden("expert, admin") : HttpResponse.json(counts);
  }),
  http.get(`${BASE}/complaints/mine`, ({ request }) => {
    const u = userOf(request);
    if (!u) return unauthorized();
    return u.role === "expert" ? forbidden("intake, admin") : HttpResponse.json([]);
  }),
  http.get(`${BASE}/review/product-queue`, () => HttpResponse.json([])),
  http.get(`${BASE}/queues/:product`, () => HttpResponse.json([])),
  http.get(`${BASE}/complaints/:id/history`, ({ params }) => HttpResponse.json(history(Number(params.id)))),
];

export const server = setupServer(...defaultHandlers);
