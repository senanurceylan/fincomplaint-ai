import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import type { ComplaintOut } from "../api/types";
import { BASE, complaint, summary } from "../test/fixtures";
import { renderApp } from "../test/render";
import { server } from "../test/server";

function withComplaint(c: ComplaintOut) {
  server.use(
    http.get(`${BASE}/review/product-queue`, () => HttpResponse.json([summary({ id: c.id, status: c.status })])),
    http.get(`${BASE}/complaints/:id`, () => HttpResponse.json(c)),
  );
}

describe("Uzman İnceleme", () => {
  it("boş kuyruk durumu", async () => {
    renderApp("/inceleme", "expert");
    expect(await screen.findByText("Kuyruk boş")).toBeInTheDocument();
    expect(screen.getByText("Bir şikâyet seçin")).toBeInTheDocument();
  });

  it("ürün kuyruğunda sayfalama ve tamamlananları gösterme parametresi", async () => {
    const urls: string[] = [];
    server.use(
      http.get(`${BASE}/queues/:product`, ({ request }) => {
        urls.push(request.url);
        return HttpResponse.json([summary({ id: 9, status: "NEEDS_ISSUE_REVIEW", queue_product: "Kredi kartı" })]);
      }),
    );
    renderApp("/inceleme?kuyruk=Kredi%20kart%C4%B1", "expert");
    expect(await screen.findByText("#9")).toBeInTheDocument();
    await userEvent.click(screen.getByLabelText("Tamamlananları da göster"));
    await waitFor(() => expect(urls.some((u) => u.includes("include_completed=true"))).toBe(true));
    expect(decodeURIComponent(urls[0])).toContain("/queues/Kredi kartı");
  });

  it("ürün değişince öneri önizlemesi alır, düzeltmeyi gönderir", async () => {
    const c = complaint();
    withComplaint(c);
    let previewFor: string | null = null;
    let decided: unknown;
    server.use(
      http.get(`${BASE}/complaints/:id/issue-suggestions`, ({ request }) => {
        previewFor = new URL(request.url).searchParams.get("product");
        return HttpResponse.json([
          { rank: 1, issue: "hatalı bilgi", score: 0.5 },
          { rank: 2, issue: "izinsiz sorgu", score: 0.3 },
          { rank: 3, issue: "soruşturma sorunu", score: 0.2 },
        ]);
      }),
      http.post(`${BASE}/complaints/:id/product`, async ({ request }) => {
        decided = await request.json();
        return HttpResponse.json(
          complaint({
            status: "NEEDS_ISSUE_REVIEW",
            queue_product: "Kredi raporu",
            product_source: "EXPERT",
            current_issue_suggestions_for: "Kredi raporu",
            current_issue_suggestions: [
              { rank: 1, issue: "hatalı bilgi", score: 0.5 },
              { rank: 2, issue: "izinsiz sorgu", score: 0.3 },
              { rank: 3, issue: "soruşturma sorunu", score: 0.2 },
            ],
          }),
        );
      }),
    );
    renderApp("/inceleme?sikayet=7", "expert");
    expect(await screen.findByText("Yapay test metni: kart ve rapor sorunu")).toBeInTheDocument();
    expect(screen.getByText(/Önce ürün uzman tarafından belirlenmeli/)).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Ürün"), "Kredi raporu");
    expect(await screen.findByText(/Önizleme \(kaydedilmedi\)/)).toBeInTheDocument();
    expect(previewFor).toBe("Kredi raporu");
    await userEvent.type(screen.getByLabelText(/^Not/), "rapor şikâyeti");
    await userEvent.click(screen.getByRole("button", { name: "Ürünü düzelt" }));
    expect(await screen.findByText("2. Nihai sorunu seçin")).toBeInTheDocument();
    expect(decided).toEqual({ product: "Kredi raporu", note: "rapor şikâyeti" });
    expect(screen.getByRole("radio", { name: /hatalı bilgi/ })).toBeInTheDocument();
  });

  it("sorun seçimi onay ister; onaydan sonra kayıt kilitlenir", async () => {
    const c = complaint({ status: "NEEDS_ISSUE_REVIEW", queue_product: "Kredi kartı", product_source: "MODEL_AUTO" });
    withComplaint(c);
    let posted: unknown;
    server.use(
      http.post(`${BASE}/complaints/:id/issue`, async ({ request }) => {
        posted = await request.json();
        return HttpResponse.json({
          ...c,
          status: "COMPLETED",
          final_issue: "diğer kart sorunu",
          completed_at: "2026-10-31T13:00:00Z",
        });
      }),
    );
    renderApp("/inceleme?sikayet=7", "expert");
    await screen.findByText("2. Nihai sorunu seçin");
    // Top-3 dışından ürünün başka bir sorun sınıfı
    await userEvent.selectOptions(screen.getByLabelText("Diğer sorun sınıfı"), "diğer kart sorunu");
    await userEvent.click(screen.getByRole("button", { name: "Sorunu seç ve tamamla" }));
    expect(posted).toBeUndefined();
    const dialog = screen.getByRole("alertdialog");
    expect(within(dialog).getByText(/bir daha\s+düzenlenemez/)).toBeInTheDocument();
    await userEvent.click(within(dialog).getByRole("button", { name: "Onayla ve tamamla" }));
    expect(await screen.findByText("Bu şikâyet tamamlandı ve kilitli.")).toBeInTheDocument();
    expect(posted).toEqual({ issue: "diğer kart sorunu", note: null });
    expect(screen.queryByRole("button", { name: /Ürünü/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Sorunu seç ve tamamla" })).not.toBeInTheDocument();
  });

  it("tamamlanan kayıtta düzenleme formu yoktur", async () => {
    withComplaint(
      complaint({ status: "COMPLETED", queue_product: "Kredi kartı", final_issue: "kart çalındı", product_source: "EXPERT" }),
    );
    renderApp("/inceleme?sikayet=7", "expert");
    expect(await screen.findByText("Bu şikâyet tamamlandı ve kilitli.")).toBeInTheDocument();
    expect(screen.queryByLabelText("Ürün")).not.toBeInTheDocument();
    expect(screen.queryByRole("radio")).not.toBeInTheDocument();
  });

  it("409 çakışmasını gösterir ve kaydı yeniden yükler", async () => {
    const c = complaint({ status: "NEEDS_ISSUE_REVIEW", queue_product: "Kredi kartı" });
    let gets = 0;
    server.use(
      http.get(`${BASE}/review/product-queue`, () => HttpResponse.json([])),
      http.get(`${BASE}/complaints/:id`, () => (gets++, HttpResponse.json(c))),
      http.post(`${BASE}/complaints/:id/issue`, () =>
        HttpResponse.json({ detail: "şikâyet zaten tamamlandı" }, { status: 409 }),
      ),
    );
    renderApp("/inceleme?sikayet=7", "expert");
    await userEvent.click(await screen.findByRole("radio", { name: /kart çalındı/ }));
    await userEvent.click(screen.getByRole("button", { name: "Sorunu seç ve tamamla" }));
    await userEvent.click(screen.getByRole("button", { name: "Onayla ve tamamla" }));
    expect(await screen.findByText(/şikâyet zaten tamamlandı/)).toBeInTheDocument();
    await waitFor(() => expect(gets).toBeGreaterThan(1));
  });

  it("işlem geçmişini kullanıcı adlarıyla gösterir", async () => {
    withComplaint(complaint());
    renderApp("/inceleme?sikayet=7", "admin");
    expect(await screen.findByText("Şikâyet gönderildi")).toBeInTheDocument();
    expect(screen.getByText(/giris/)).toBeInTheDocument();
    expect(screen.getByText(/Sistem \/ model/)).toBeInTheDocument();
  });
});
