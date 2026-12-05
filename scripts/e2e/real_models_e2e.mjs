// Gerçek modeller + PostgreSQL + FastAPI + React arayüzü için uçtan uca test (Playwright, Chromium).
//
// CI'da çalışmaz: gerçek model dosyaları (models/) GitHub'da yok. Yerelde, BOŞ bir veritabanıyla çalıştırılır.
// Ön koşullar (docs/BACKEND_KURULUM.md, docs/FRONTEND_KURULUM.md):
//   1) PostgreSQL 16, `python -m fincomplaint.api.cli init-db`, üç kullanıcı (intake / expert / admin)
//   2) uvicorn fincomplaint.api.main:app --port 8000   (FINCOMPLAINT_MODEL_DIR=models, SHA256 doğrulamalı)
//   3) cd frontend && npm run dev                      (http://127.0.0.1:5173, /api -> :8000)
// Çalıştır:
//   FC_INTAKE_TOKEN=... FC_EXPERT_TOKEN=... FC_ADMIN_TOKEN=... node scripts/e2e/real_models_e2e.mjs
//   (Playwright yoksa: cd frontend && npx -y playwright@1 install chromium; NODE_PATH ile bulunabilir olmalı)
// Ortam: FC_UI (varsayılan http://127.0.0.1:5173), FC_API (http://127.0.0.1:8000), FC_E2E_OUT (ekran görüntüleri)
//
// Metinler arayüzdeki ELLE YAZILMIŞ demo metinleridir (frontend/src/content/demoTexts.ts); gerçek şikâyet değildir.
// Tokenlar loga ve sonuç dosyasına yazılmaz.

import { mkdirSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const UI = process.env.FC_UI ?? "http://127.0.0.1:5173";
const API = process.env.FC_API ?? "http://127.0.0.1:8000";
const OUT = process.env.FC_E2E_OUT ?? "e2e-output";
const T = { intake: process.env.FC_INTAKE_TOKEN, expert: process.env.FC_EXPERT_TOKEN, admin: process.env.FC_ADMIN_TOKEN };
for (const [k, v] of Object.entries(T)) if (!v) throw new Error(`token eksik: ${k}`);
mkdirSync(OUT, { recursive: true });

const results = [];
let failed = 0;
function check(name, ok, detail = undefined) {
  results.push({ check: name, ok: !!ok, ...(detail === undefined ? {} : { detail }) });
  if (!ok) failed++;
  console.log(`${ok ? "OK  " : "FAIL"} ${name}${!ok && detail !== undefined ? `  ${JSON.stringify(detail)}` : ""}`);
}

async function api(method, path, token, body) {
  const r = await fetch(`${API}${path}`, {
    method,
    headers: { Authorization: `Bearer ${token}`, ...(body ? { "Content-Type": "application/json" } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  const text = await r.text();
  return { status: r.status, body: text ? JSON.parse(text) : null };
}

const DEMO = {
  credit: "Kimlik hırsızlığı / kredi raporu",
  mortgage: "Konut kredisi / escrow",
  vague: "Belirsiz kısa metin",
};

const browser = await chromium.launch();
const shot = (page, name) => page.screenshot({ path: `${OUT}/${name}.png`, fullPage: true });

async function noHorizontalOverflow(page) {
  return page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth);
}

async function login(page, token) {
  await page.goto(`${UI}/giris`);
  await page.getByLabel("Erişim tokenı").fill(token);
  await page.getByRole("button", { name: "Giriş yap" }).click();
}

// Dashboard'daki sayaç kartından sayıyı okur (etiketten sonraki ilk sayı)
async function stats(page) {
  await page.getByText("Tamamlanan şikâyet").waitFor();
  const num = async (label) => {
    const card = page.locator("main p", { hasText: new RegExp(`^${label}$`) }).first().locator("xpath=..");
    const v = (await card.locator("p").nth(1).textContent()) ?? "";
    return /^[\d.]+$/.test(v.trim()) ? Number(v.trim().replace(/\./g, "")) : null;
  };
  return { product_review: await num("Uzman ürün inceleme kuyruğu"), issue_review: await num("Sorun seçimi bekleyen"),
    completed: await num("Tamamlanan şikâyet") };
}

const apiStats = (q) => ({ product_review: q.product_review,
  issue_review: Object.values(q.issue_review_by_product).reduce((a, b) => a + b, 0), completed: q.completed });

async function nav(page, label) {
  await page.getByRole("link", { name: label }).first().click();
}

// ----------------------------------------------------------------------------------------------- model sürümü
const info = await api("GET", "/model/info", T.admin);
check("GET /model/info: eşik 0,83 ve 9 ürün", info.body.product_threshold === 0.83 && info.body.products.length === 9,
  { threshold: info.body.product_threshold, version: info.body.model_version });
const VERSION = info.body.model_version;

// ----------------------------------------------------------------------------------------------- 1. giriş
{
  const ctx = await browser.newContext({ viewport: { width: 1360, height: 900 } });
  const page = await ctx.newPage();
  await login(page, "yanlis-token");
  await page.getByRole("alert").waitFor();
  check("yanlış token: giriş reddedilir", page.url().endsWith("/giris"));
  const stored = await page.evaluate(() => [localStorage.length, sessionStorage.length, document.cookie]);
  check("token tarayıcı deposuna yazılmaz", stored[0] === 0 && stored[1] === 0 && stored[2] === "", stored);
  await ctx.close();
}

// ----------------------------------------------------------------------------------------------- 2. intake
const saved = {};
{
  const ctx = await browser.newContext({ viewport: { width: 1360, height: 900 } });
  const page = await ctx.newPage();
  await login(page, T.intake);
  await page.getByText(VERSION).first().waitFor();
  check("intake girişi; Dashboard model sürümünü gösterir", true, VERSION);
  check("intake menüsünde Uzman İnceleme yok", (await page.getByRole("link", { name: "Uzman İnceleme" }).count()) === 0);
  const stored = await page.evaluate(() => [localStorage.length, sessionStorage.length, document.cookie]);
  check("girişten sonra da token tarayıcı deposunda yok", stored[0] === 0 && stored[1] === 0 && stored[2] === "", stored);

  await nav(page, "Şikâyet Analizi");
  for (const [key, label] of Object.entries(DEMO)) {
    await page.getByRole("button", { name: label }).click();
    const text = await page.locator("#narrative").inputValue();
    const expected = (await api("POST", "/analyze", T.intake, { narrative: text })).body;
    await page.getByRole("button", { name: "Kaydetmeden analiz et" }).click();
    const sec = page.getByRole("region", { name: "Ürün tahmini" });
    await sec.getByText(expected.decision).waitFor();
    const secText = await sec.innerText();
    check(`[${key}] analiz: arayüz ürünü ve kararı API ile aynı`, secText.includes(expected.product) &&
      secText.includes(expected.decision), { product: expected.product, conf: expected.product_confidence, decision: expected.decision });
    const issues = await page.getByRole("region", { name: "Sorun önerileri" }).innerText();
    check(`[${key}] analiz: Top-3 sorun önerisi arayüzde, yüzde yok`, expected.issue_suggestions.every((s) => issues.includes(s.issue)) &&
      !/%/.test(issues.replace(/%5/g, "")), expected.issue_suggestions.map((s) => s.issue));
    if (key !== "vague") await shot(page, `0${key === "credit" ? 1 : 2}-analiz-${key}-${expected.decision}`);
    await page.locator("#ref").fill(`E2E-${key}`);
    const [resp] = await Promise.all([
      page.waitForResponse((r) => r.url().endsWith("/api/complaints") && r.request().method() === "POST"),
      page.getByRole("button", { name: "Şikâyeti kaydet" }).click(),
    ]);
    const body = await resp.json();
    saved[key] = { id: body.id, status: body.status, decision: expected.decision, product: expected.product,
      alternatives: expected.product_alternatives };
    check(`[${key}] kayıt: durum karar ile tutarlı`, resp.status() === 201 &&
      (expected.decision === "AUTO_ASSIGN_PRODUCT_QUEUE" ? body.status === "NEEDS_ISSUE_REVIEW" && body.queue_product === expected.product
        : body.status === "NEEDS_PRODUCT_REVIEW" && body.queue_product === null), { id: body.id, status: body.status });
    check(`[${key}] kayıt yanıtında metin yok (intake)`, body.narrative === null);
    await page.getByRole("button", { name: label }).click();        // formu sıfırlamak için sayfayı yeniden aç
    await nav(page, "Dashboard");
    await nav(page, "Şikâyet Analizi");
  }
  await nav(page, "Dashboard");
  for (const key of Object.keys(DEMO)) await page.getByText(`E2E-${key}`).first().waitFor();
  check("intake Dashboard: kendi 3 kaydı listelenir", true);
  await shot(page, "03-dashboard-intake");

  const c = await api("GET", `/complaints/${saved.credit.id}`, T.intake);
  check("intake: şikâyet metnini göremez (narrative null)", c.status === 200 && c.body.narrative === null);
  check("intake: işlem geçmişine erişemez (403)", (await api("GET", `/complaints/${saved.credit.id}/history`, T.intake)).status === 403);
  check("intake: uzman kuyruğuna erişemez (403)", (await api("GET", "/review/product-queue", T.intake)).status === 403);
  await page.getByRole("button", { name: "Çıkış" }).click();
  await page.getByRole("button", { name: "Giriş yap" }).waitFor();
  check("çıkış: giriş ekranına döner", true);
  await ctx.close();
}

// ----------------------------------------------------------------------------------------------- 3. uzman
{
  const ctx = await browser.newContext({ viewport: { width: 1360, height: 900 } });
  const page = await ctx.newPage();
  await login(page, T.expert);
  await page.getByText(VERSION).first().waitFor();
  const q = apiStats((await api("GET", "/queues", T.expert)).body);
  const ui = await stats(page);
  check("uzman Dashboard sayaçları = GET /queues (başlangıç)", JSON.stringify(ui) === JSON.stringify(q) &&
    q.completed === 0 && q.product_review + q.issue_review === 3, { ui, api: q });
  await shot(page, "04-dashboard-uzman");

  await nav(page, "Uzman İnceleme");
  const toReview = Object.entries(saved).filter(([, s]) => s.status === "NEEDS_PRODUCT_REVIEW");
  check("en az bir kayıt ürün incelemesinde", toReview.length >= 1, toReview.map(([k]) => k));
  const [rkey, r] = toReview[0];
  await page.getByRole("button", { name: /Ürün incelemesi/ }).click();
  await page.getByRole("list", { name: "Kuyruktaki şikâyetler" }).getByRole("button", { name: new RegExp(`#${r.id}\\b`) }).click();
  await page.getByText("1. Ürünü belirleyin").waitFor();
  check(`[${rkey}] ürün incelemesinde sorun formu kapalı`, await page.getByText("Önce ürün uzman tarafından belirlenmeli").isVisible());

  // modelin tahmini dışındaki ikinci alternatifle düzelt; önizleme Top-3 API ile aynı olmalı
  const newProduct = r.alternatives.find((a) => a.product !== r.product).product;
  await page.locator("#product").selectOption(newProduct);
  const preview = (await api("GET", `/complaints/${r.id}/issue-suggestions?product=${encodeURIComponent(newProduct)}`, T.expert)).body;
  await page.getByText("Önizleme Top-3").waitFor();
  const prevText = await page.locator("main").innerText();
  check(`[${rkey}] ürün değişince önizleme Top-3 = API (kaydedilmeden)`, preview.every((s) => prevText.includes(s.issue)),
    { from: r.product, to: newProduct, preview: preview.map((s) => s.issue) });
  await shot(page, "05-urun-duzeltme-onizleme");
  await page.getByRole("button", { name: "Ürünü düzelt" }).click();
  await page.getByText("2. Nihai sorunu seçin").waitFor();
  const after = (await api("GET", `/complaints/${r.id}`, T.expert)).body;
  check(`[${rkey}] düzeltme sonrası Top-3 yeni ürüne göre yeniden hesaplandı`, after.queue_product === newProduct &&
    after.current_issue_suggestions_for === newProduct &&
    JSON.stringify(after.current_issue_suggestions.map((s) => s.issue)) === JSON.stringify(preview.map((s) => s.issue)), after.current_issue_suggestions);

  // iki adımlı sorun seçimi (öneri 1)
  const pick = after.current_issue_suggestions[0].issue;
  await page.getByRole("radio", { name: new RegExp(pick.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")) }).check();
  await page.getByRole("button", { name: "Sorunu seç ve tamamla" }).click();
  check("sorun seçimi onay adımı ister", await page.getByRole("alertdialog", { name: "Sorun seçimini onayla" }).isVisible());
  await shot(page, "06-sorun-onay");
  await page.getByRole("button", { name: "Onayla ve tamamla" }).click();
  await page.getByText("Bu şikâyet tamamlandı ve kilitli.").waitFor();
  check(`[${rkey}] tamamlanan kayıtta karar formu yok`, (await page.getByRole("button", { name: /Sorunu seç ve tamamla|Ürünü (onayla|düzelt)/ }).count()) === 0);
  const hist = (await api("GET", `/complaints/${r.id}/history`, T.expert)).body;
  const types = hist.events.map((e) => e.event_type);
  check(`[${rkey}] geçmiş: tahmin → uzmana → düzeltme → yeniden öneri → seçim → tamamlandı`,
    ["SUBMITTED", "MODEL_PREDICTION", "SENT_TO_PRODUCT_REVIEW", "ISSUE_SUGGESTIONS_RECOMPUTED", "PRODUCT_CORRECTED",
      "ISSUE_SELECTED", "COMPLETED"].every((t) => types.includes(t)) && Object.values(hist.actors).includes("uzman"), types);
  await page.getByText("PRODUCT_CORRECTED").first().waitFor().catch(() => {});
  await shot(page, "07-tamamlandi-gecmis");
  const again = await api("POST", `/complaints/${r.id}/issue`, T.expert, { issue: pick });
  check("tamamlanmış kayda ikinci sorun kararı: 409", again.status === 409, again.body);
  const again2 = await api("POST", `/complaints/${r.id}/product`, T.expert, { product: r.product });
  check("tamamlanmış kaydın ürünü değiştirilemez: 409", again2.status === 409, again2.body);

  // otomatik atanmış kayıt: doğrudan ürün kuyruğunda, ürün incelemesi gerekmez
  const autoKey = Object.keys(saved).find((k) => saved[k].status === "NEEDS_ISSUE_REVIEW");
  check("en az bir kayıt otomatik ürün kuyruğunda", !!autoKey);
  if (autoKey) {
    const a = saved[autoKey];
    await page.getByRole("button", { name: new RegExp(`^${a.product}`) }).click();
    await page.getByRole("list", { name: "Kuyruktaki şikâyetler" }).getByRole("button", { name: new RegExp(`#${a.id}\\b`) }).click();
    await page.getByText("2. Nihai sorunu seçin").waitFor();
    check(`[${autoKey}] otomatik kayıt: ürün formu isteğe bağlı, sorun formu açık`, await page.getByText("Ürünü düzelt (isteğe bağlı)").isVisible());
    const cur = (await api("GET", `/complaints/${a.id}`, T.expert)).body;
    const p2 = cur.current_issue_suggestions[1].issue;
    await page.getByRole("radio", { name: new RegExp(p2.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")) }).check();
    await page.getByRole("button", { name: "Sorunu seç ve tamamla" }).click();
    await page.getByRole("button", { name: "Onayla ve tamamla" }).click();
    await page.getByText("Bu şikâyet tamamlandı ve kilitli.").waitFor();
    const h = (await api("GET", `/complaints/${a.id}/history`, T.expert)).body;
    const rev = h.reviews.find((x) => x.stage === "ISSUE");
    check(`[${autoKey}] Top-3'ün 2. önerisi seçildi, sıra kaydedildi; ürün kaynağı MODEL_AUTO`,
      rev && rev.suggestion_rank === 2 && rev.new_value === p2 && h.events.some((e) => e.event_type === "AUTO_ASSIGNED_TO_PRODUCT_QUEUE"), rev);
  }
  const q2 = apiStats((await api("GET", "/queues", T.expert)).body);
  await nav(page, "Dashboard");
  const ui2 = await stats(page);
  check("son durumda Dashboard = GET /queues: 2 tamamlandı, 1 açık", JSON.stringify(ui2) === JSON.stringify(q2) &&
    q2.completed === 2 && q2.product_review + q2.issue_review === 1, { ui: ui2, api: q2 });
  await nav(page, "Model İzleme");
  await page.getByText(/çevrimdışı deney/i).first().waitFor();
  check("Model İzleme: deney sonuçları canlı veriden ayrı etiketli", true);
  await shot(page, "08-model-izleme");
  await ctx.close();
}

// ----------------------------------------------------------------------------------------------- 4. mobil 390 px
{
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  await login(page, T.admin);
  await page.getByText(VERSION).first().waitFor();
  const pages = [];
  for (const label of ["Dashboard", "Şikâyet Analizi", "Uzman İnceleme", "Model İzleme"]) {
    const link = page.getByRole("link", { name: label }).first();
    if (!(await link.isVisible())) {
      const menu = page.getByRole("button", { name: /menü/i });
      if (await menu.count()) await menu.first().click();
    }
    await page.getByRole("link", { name: label }).first().click();
    await page.waitForLoadState("networkidle");
    pages.push([label, await noHorizontalOverflow(page)]);
  }
  await shot(page, "09-mobil-model-izleme");
  check("390 px: dört ekranda yatay taşma yok", pages.every(([, ok]) => ok), pages);
  await ctx.close();
}

await browser.close();
const summary = { model_version: VERSION, ui: UI, api: API, passed: results.length - failed, failed, results };
writeFileSync(`${OUT}/e2e_results.json`, JSON.stringify(summary, null, 1));
console.log(`\n${failed ? "FAIL" : "PASS"}: ${results.length - failed}/${results.length} -> ${OUT}/e2e_results.json`);
process.exit(failed ? 1 : 0);
