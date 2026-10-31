import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { delay, http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { analysis, BASE, complaint } from "../test/fixtures";
import { renderApp } from "../test/render";
import { server } from "../test/server";

const TEXT = "Someone opened a credit card in my name and it is on my report.";

async function analyze(text = TEXT) {
  const box = screen.getByLabelText("Şikâyet metni");
  await userEvent.clear(box);
  if (text) await userEvent.type(box, text);
  await userEvent.click(screen.getByRole("button", { name: "Kaydetmeden analiz et" }));
}

describe("Şikâyet Analizi", () => {
  it("boş ve kısa metni istemci tarafında reddeder, istek atmaz", async () => {
    let calls = 0;
    server.use(http.post(`${BASE}/analyze`, () => (calls++, HttpResponse.json(analysis))));
    renderApp("/analiz", "intake");
    await analyze("");
    expect(screen.getByText("Şikâyet metni boş olamaz.")).toBeInTheDocument();
    await analyze("çok kısa");
    expect(screen.getByText("Metin en az 20 karakter olmalı.")).toBeInTheDocument();
    expect(calls).toBe(0);
  });

  it("yükleme durumu ve sonuç: ürün kararı, eşik, alternatifler, Top-3", async () => {
    let body: unknown;
    server.use(
      http.post(`${BASE}/analyze`, async ({ request }) => {
        body = await request.json();
        await delay(50);
        return HttpResponse.json(analysis);
      }),
    );
    renderApp("/analiz", "expert");
    await analyze();
    expect(screen.getByRole("button", { name: "Analiz ediliyor…" })).toBeDisabled();
    expect(await screen.findByText("Analiz sonucu")).toBeInTheDocument();
    expect(body).toEqual({ narrative: TEXT });
    expect(screen.getByText("AUTO_ASSIGN_PRODUCT_QUEUE")).toBeInTheDocument();
    expect(screen.getByText(/eşik 0,83/)).toBeInTheDocument();
    const top3 = within(screen.getByRole("list", { name: "Sorun önerileri" }));
    expect(top3.getAllByRole("listitem")).toHaveLength(3);
    expect(top3.getByText("kart çalındı")).toBeInTheDocument();
    // sorun skoru yüzde/güven olarak gösterilmez
    expect(top3.getByText("sıralama skoru 0,61")).toBeInTheDocument();
    expect(top3.queryByText(/%/)).not.toBeInTheDocument();
    expect(screen.getAllByText(/kalibre edilmiş bir olasılık ya da güven değildir/).length).toBeGreaterThan(0);
    // uzman kaydedemez
    expect(screen.queryByRole("button", { name: "Şikâyeti kaydet" })).not.toBeInTheDocument();
  });

  it("PRODUCT_REVIEW kararını gösterir", async () => {
    server.use(
      http.post(`${BASE}/analyze`, () =>
        HttpResponse.json({ ...analysis, product_confidence: 0.5, decision: "PRODUCT_REVIEW" }),
      ),
    );
    renderApp("/analiz", "intake");
    await analyze();
    expect(await screen.findByText("PRODUCT_REVIEW")).toBeInTheDocument();
    expect(screen.getByText(/ürünü uzman belirler/)).toBeInTheDocument();
  });

  it("backend 422 mesajını gösterir", async () => {
    server.use(
      http.post(`${BASE}/analyze`, () =>
        HttpResponse.json({ detail: "temizlenmiş metin en az 20 karakter olmalı" }, { status: 422 }),
      ),
    );
    renderApp("/analiz", "intake");
    await analyze("XXXX XXXX XXXX XXXX XXXX XXXX");
    expect(await screen.findByRole("alert")).toHaveTextContent("Geçersiz istek: temizlenmiş metin en az 20 karakter olmalı");
  });

  it("intake kaydeder: POST /complaints, sorun otomatik atanmaz", async () => {
    let body: unknown;
    server.use(
      http.post(`${BASE}/complaints`, async ({ request }) => {
        body = await request.json();
        return HttpResponse.json(
          complaint({ id: 55, status: "NEEDS_ISSUE_REVIEW", queue_product: "Kredi kartı", narrative: null }),
          { status: 201 },
        );
      }),
    );
    renderApp("/analiz", "intake");
    await analyze();
    await screen.findByText("Analiz sonucu");
    await userEvent.type(screen.getByLabelText(/Dış referans/), "REF-1");
    await userEvent.click(screen.getByRole("button", { name: "Şikâyeti kaydet" }));
    expect(await screen.findByText("Şikâyet #55 kaydedildi.")).toBeInTheDocument();
    expect(body).toEqual({ narrative: TEXT, external_ref: "REF-1" });
    expect(screen.getByText(/Sorun etiketi otomatik atanmadı/)).toBeInTheDocument();
  });

  it("metin değişince eski sonuçla kaydetmeyi engeller", async () => {
    renderApp("/analiz", "intake");
    await analyze();
    await screen.findByText("Analiz sonucu");
    await userEvent.type(screen.getByLabelText("Şikâyet metni"), " ek");
    expect(screen.getByText("Metin değişti, sonuç güncel değil")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Şikâyeti kaydet" })).toBeDisabled();
  });

  it("409 çakışmasını gösterir", async () => {
    server.use(
      http.post(`${BASE}/complaints`, () => HttpResponse.json({ detail: "external_ref zaten kayıtlı" }, { status: 409 })),
    );
    renderApp("/analiz", "admin");
    await analyze();
    await screen.findByText("Analiz sonucu");
    await userEvent.click(screen.getByRole("button", { name: "Şikâyeti kaydet" }));
    expect(await screen.findByText(/external_ref zaten kayıtlı/)).toBeInTheDocument();
  });
});
