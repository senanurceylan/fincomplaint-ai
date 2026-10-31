import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import research from "../content/research-results.json";
import { renderApp } from "../test/render";

describe("Model İzleme", () => {
  it("deney verisini canlı veriden ayırır ve Aşama 4 başarısızlığını açıkça gösterir", async () => {
    renderApp("/model", "intake");
    expect(
      screen.getByText("Bu sayfanın geri kalanı çevrimdışı deney sonucudur, canlı operasyon verisi değildir."),
    ).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "%5 ortak hata hedefi sağlanamadı" })).toBeInTheDocument();
    expect(research.phase4_joint_target.achieved).toBe(false);
    // ürün otomasyonu ve sorun önerisi ayrı bölümlerde
    expect(screen.getByRole("heading", { name: "Ürün kuyruğuna otomatik atama (yalnızca ürün)" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Sorun önerileri: Top-1 / Top-3 isabeti" })).toBeInTheDocument();
    // raporlanan ölçümler (reports/phase5/phase5_eval.json)
    const stat = (label: string) => screen.getByText(label).parentElement!;
    expect(stat("Otomatik atanan (test)")).toHaveTextContent("%39,2");
    expect(stat("Bu kısımda ürün hatası")).toHaveTextContent("%3,6");
    expect(stat("Top-3, doğru ürünle")).toHaveTextContent("0,929");
    for (const y of ["2022", "2023", "2024", "2025"]) expect(screen.getAllByText(y).length).toBeGreaterThan(0);
    // canlı model şeridi /model/info'dan
    expect(await screen.findByText("fc-test-0001")).toBeInTheDocument();
  });
});
