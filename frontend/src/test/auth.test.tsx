import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { getToken } from "../auth/tokenStore";
import { BASE, TOKENS } from "./fixtures";
import { renderApp } from "./render";
import { server } from "./server";

describe("oturum ve rol koruması", () => {
  it("oturum yoksa giriş ekranına yönlendirir", () => {
    renderApp("/inceleme");
    expect(screen.getByLabelText("Erişim tokenı")).toBeInTheDocument();
  });

  it("geçersiz token 401 mesajı gösterir ve saklanmaz", async () => {
    renderApp("/");
    await userEvent.type(screen.getByLabelText("Erişim tokenı"), "yanlis");
    await userEvent.click(screen.getByRole("button", { name: "Giriş yap" }));
    expect(await screen.findByText("Token geçersiz ya da kullanıcı pasif.")).toBeInTheDocument();
    expect(getToken()).toBeNull();
  });

  it("geçerli token ile giriş: token yalnızca bellekte, rol menüsü doğru", async () => {
    renderApp("/");
    const input = screen.getByLabelText("Erişim tokenı");
    expect(input).toHaveAttribute("type", "password");
    await userEvent.type(input, TOKENS.intake);
    await userEvent.click(screen.getByRole("button", { name: "Giriş yap" }));
    expect(await screen.findByText("Gönderdiğim şikâyetler")).toBeInTheDocument();
    expect(getToken()).toBe(TOKENS.intake);
    expect(JSON.stringify({ ...localStorage })).not.toContain(TOKENS.intake);
    expect(JSON.stringify({ ...sessionStorage })).not.toContain(TOKENS.intake);
    expect(document.cookie).not.toContain(TOKENS.intake);
    expect(screen.queryByRole("link", { name: "Uzman İnceleme" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Çıkış" }));
    expect(getToken()).toBeNull();
    expect(screen.getByLabelText("Erişim tokenı")).toBeInTheDocument();
  });

  it("intake uzman ekranını açamaz ve kuyruk isteği atmaz", async () => {
    let queueCalls = 0;
    server.use(
      http.get(`${BASE}/queues`, () => {
        queueCalls++;
        return HttpResponse.json({}, { status: 403 });
      }),
    );
    renderApp("/inceleme", "intake");
    expect(await screen.findByText("Bu ekran için yetkiniz yok")).toBeInTheDocument();
    expect(queueCalls).toBe(0);
  });

  it("oturum ortasında 401 gelirse giriş ekranına döner", async () => {
    server.use(http.get(`${BASE}/queues`, () => HttpResponse.json({ detail: "pasif" }, { status: 401 })));
    renderApp("/", "expert");
    expect(await screen.findByText(/Oturum kapandı \(401\)/)).toBeInTheDocument();
    expect(getToken()).toBeNull();
  });

  it("backend 403 dönerse yetki mesajı gösterilir (arayüz rolü yanılsa bile)", async () => {
    server.use(
      http.get(`${BASE}/review/product-queue`, () =>
        HttpResponse.json({ detail: "bu işlem için rol gerekli: expert, admin" }, { status: 403 }),
      ),
    );
    renderApp("/inceleme", "expert");
    await waitFor(() => expect(screen.getAllByText(/yetkiniz yok/).length).toBeGreaterThan(0));
  });
});
