import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { BASE, summary } from "../test/fixtures";
import { renderApp } from "../test/render";
import { server } from "../test/server";

describe("Dashboard", () => {
  it("uzman: kuyruk sayıları, tamamlanan ve model bilgisi", async () => {
    renderApp("/", "expert");
    expect(await screen.findByText("Uzman ürün inceleme kuyruğu")).toBeInTheDocument();
    const stat = (label: string) => screen.getByText(label).parentElement!;
    expect(within(stat("Uzman ürün inceleme kuyruğu")).getByText("2")).toBeInTheDocument();
    expect(within(stat("Sorun seçimi bekleyen")).getByText("5")).toBeInTheDocument();
    expect(within(stat("Tamamlanan şikâyet")).getByText("11")).toBeInTheDocument();
    expect(await screen.findByText("fc-test-0001")).toBeInTheDocument();
    expect(screen.getByText("0,83")).toBeInTheDocument();
    // uzman kendi gönderim listesini görmez (bu rol şikâyet göndermez)
    expect(screen.queryByText("Gönderdiğim şikâyetler")).not.toBeInTheDocument();
  });

  it("uzman: kuyruklar boşsa boş durum", async () => {
    server.use(
      http.get(`${BASE}/queues`, () => HttpResponse.json({ product_review: 0, issue_review_by_product: {}, completed: 0 })),
    );
    renderApp("/", "expert");
    expect(await screen.findByText("Bekleyen şikâyet yok")).toBeInTheDocument();
  });

  it("intake: yalnızca kendi kayıtlarının durumu, kuyruk istatistiği yok", async () => {
    let queueCalls = 0;
    server.use(
      http.get(`${BASE}/queues`, () => {
        queueCalls++;
        return HttpResponse.json({});
      }),
      http.get(`${BASE}/complaints/mine`, () =>
        HttpResponse.json([summary({ id: 41, status: "NEEDS_ISSUE_REVIEW", queue_product: "Kredi kartı", product_source: "MODEL_AUTO" })]),
      ),
    );
    renderApp("/", "intake");
    expect(await screen.findByText("#41")).toBeInTheDocument();
    expect(screen.getByText("Sorun seçimi bekliyor")).toBeInTheDocument();
    expect(screen.queryByText("Tamamlanan şikâyet")).not.toBeInTheDocument();
    expect(queueCalls).toBe(0);
  });

  it("API hatasında yeniden deneme düğmeli hata kutusu", async () => {
    server.use(http.get(`${BASE}/model/info`, () => HttpResponse.json({ detail: "çöktü" }, { status: 500 })));
    renderApp("/", "intake");
    expect(await screen.findByText(/Sunucu hatası \(500\)/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Yeniden dene" })).toBeInTheDocument();
  });
});
