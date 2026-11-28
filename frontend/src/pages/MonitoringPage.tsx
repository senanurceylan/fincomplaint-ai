import type { ReactElement, ReactNode } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useModelInfo } from "../api/queries";
import { ErrorBox, Spinner } from "../components/Feedback";
import { PageHeader } from "../components/Layout";
import { Card, Stat } from "../components/ui";
import research from "../content/research-results.json";
import { fmtDec2, fmtDec3, fmtNum, fmtPct } from "../lib/format";

const R = research;
const REPO = "https://github.com/senanurceylan/fincomplaint-ai/blob/main/";
const C = { navy: "#15305a", navyLight: "#7e9fd0", teal: "#0d9488", tealLight: "#5eead4", rose: "#e11d48", amber: "#d97706" };
const pctTick = (v: number) => fmtPct(v).replace(",0", "");
const tip = (v: unknown) => fmtPct(Number(v));

export function MonitoringPage() {
  const pp = R.product_policy;
  const is = R.issue_suggestions;
  const p4 = R.phase4_joint_target;
  return (
    <>
      <PageHeader
        title="Model İzleme ve Araştırma Sonuçları"
        description="Aşama 1–5'in raporlanmış ölçümleri. Ürün otomasyonu ile sorun önerisi başarısı ayrı gösterilir."
      />

      <div className="space-y-6">
        <LiveModelStrip />

        <div
          role="note"
          className="rounded-xl border border-navy-200 bg-navy-50 px-4 py-3 text-sm text-navy-900"
          aria-label="Deney verisi uyarısı"
        >
          <p className="font-semibold">Bu sayfanın geri kalanı çevrimdışı deney sonucudur, canlı operasyon verisi değildir.</p>
          <p className="mt-1 text-navy-800">{R.disclaimer}</p>
          <p className="mt-1 text-xs text-navy-700">
            Kaynak: <code>{R.generated_by}</code> · şema v{R.schema_version} · etiket {R.dataset.label_version} · eğitim{" "}
            {fmtNum(R.dataset.train_rows)} · test {fmtNum(R.dataset.test_rows)} kayıt
          </p>
        </div>

        {/* ---------------------------------------------------------------- Ürün */}
        <Section
          id="urun"
          kicker="Aşama 2–3 · backend'deki politika"
          title="Ürün kuyruğuna otomatik atama (yalnızca ürün)"
          note={pp.scope}
        >
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Stat label="Ürün eşiği" value={fmtDec2(pp.threshold)} hint={`${pp.method}`} tone="navy" />
            <Stat
              label="Otomatik atanan (test)"
              value={fmtPct(pp.test_all.auto_share)}
              hint={`${fmtNum(pp.test_all.auto_count)} / ${fmtNum(pp.test_all.rows)} kayıt`}
              tone="teal"
            />
            <Stat
              label="Bu kısımda ürün hatası"
              value={fmtPct(pp.test_all.product_error_in_auto)}
              hint={`%95 GA ${fmtPct(pp.test_all.product_error_ci95[0])}–${fmtPct(pp.test_all.product_error_ci95[1])} · hedef ≤ ${fmtPct(pp.target_error)}`}
              tone="teal"
            />
            <Stat
              label="Ürünü uzmana giden (test)"
              value={fmtNum(pp.test_all.product_review_load)}
              hint="Sorun kararı ise kayıtların tamamında uzmanda"
              tone="amber"
            />
          </div>
          <div className="mt-5 grid gap-6 lg:grid-cols-2">
            <ChartBox title="Yıllara göre otomatik kısımdaki ürün hatası" caption="Kesikli çizgi: %5 ürün hata hedefi">
              <LineChart data={pp.by_year} margin={{ top: 10, right: 16, left: 0, bottom: 0 }}>
                <CartesianGrid stroke="#e2e8f0" vertical={false} />
                <XAxis dataKey="year" tick={{ fontSize: 12 }} />
                <YAxis domain={[0, 0.06]} tickFormatter={pctTick} tick={{ fontSize: 12 }} width={44} />
                <Tooltip formatter={tip} />
                <ReferenceLine y={0.05} stroke={C.amber} strokeDasharray="6 4" label={{ value: "hedef %5", position: "insideTopRight", fontSize: 11, fill: C.amber }} />
                <Line type="monotone" dataKey="product_error_in_auto" name="Ürün hatası" stroke={C.teal} strokeWidth={2.5} dot={{ r: 4 }} />
              </LineChart>
            </ChartBox>
            <Table
              caption="Test yıllarına göre (eşik 0,83)"
              head={["Yıl", "Kayıt", "Otomatik pay", "Ürün hatası", "%95 GA", "Ürünü uzmana"]}
              rows={pp.by_year.map((y) => [
                y.year,
                fmtNum(y.rows),
                fmtPct(y.auto_share),
                fmtPct(y.product_error_in_auto),
                `${fmtPct(y.product_error_ci95[0])}–${fmtPct(y.product_error_ci95[1])}`,
                fmtNum(y.product_review_load),
              ])}
            />
          </div>
          <p className="mt-3 text-xs text-slate-500">
            Hata her yıl artıyor (zaman kayması); 2025'te üst güven sınırı %5'i aşıyor. Eşiğin periyodik olarak yeniden
            seçilmesi gerekecek.
          </p>
        </Section>

        {/* ---------------------------------------------------------------- Sorun önerileri */}
        <Section
          id="sorun"
          kicker="Aşama 3 ve 5 · uzman destek"
          title="Sorun önerileri: Top-1 / Top-3 isabeti"
          note={is.scope}
        >
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Stat label="Top-3, doğru ürünle" value={fmtDec3(is.test_all.true_product_top3)} hint="Uzman ürünü doğru belirlediğinde" tone="teal" />
            <Stat label="Top-3, tahmin edilen ürünle" value={fmtDec3(is.test_all.pred_product_top3)} hint="Ürün düzeltilmeden" tone="navy" />
            <Stat label="Top-1, doğru ürünle" value={fmtDec3(is.test_all.true_product_top1)} tone="slate" />
            <Stat label="Sorun sınıfı" value={fmtNum(is.issue_classes_total)} hint="Ürün başına 5–16" tone="slate" />
          </div>
          <div className="mt-5 grid gap-6 lg:grid-cols-2">
            <ChartBox title="Yıllara göre isabet" caption="Bu oranlar eşik ya da güven değildir; sorun otomatik atanmaz.">
              <BarChart data={is.by_year} margin={{ top: 10, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid stroke="#e2e8f0" vertical={false} />
                <XAxis dataKey="year" tick={{ fontSize: 12 }} />
                <YAxis domain={[0, 1]} tickFormatter={pctTick} tick={{ fontSize: 12 }} width={44} />
                <Tooltip formatter={(v) => fmtDec3(Number(v))} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="true_product_top3" name="Top-3 (doğru ürün)" fill={C.teal} />
                <Bar dataKey="pred_product_top3" name="Top-3 (tahmin ürün)" fill={C.tealLight} />
                <Bar dataKey="true_product_top1" name="Top-1 (doğru ürün)" fill={C.navy} />
                <Bar dataKey="pred_product_top1" name="Top-1 (tahmin ürün)" fill={C.navyLight} />
              </BarChart>
            </ChartBox>
            <div className="space-y-4">
              <Table
                caption="Ürün kararına göre (test)"
                head={["Grup", "Kayıt", "Doğru ürün Top-1/Top-3", "Tahmin ürün Top-1/Top-3"]}
                rows={is.by_group.map((g) => [
                  g.group,
                  fmtNum(g.rows),
                  `${fmtDec3(g.true_product_top1)} / ${fmtDec3(g.true_product_top3)}`,
                  `${fmtDec3(g.pred_product_top1)} / ${fmtDec3(g.pred_product_top3)}`,
                ])}
              />
              <Table
                caption="Ürün bazında (test, doğru ürün)"
                head={["Ürün", "Sınıf", "Kayıt", "Top-1", "Top-3"]}
                rows={is.per_product.map((p) => [p.product, p.issue_classes, fmtNum(p.rows), fmtDec3(p.true_product_top1), fmtDec3(p.true_product_top3)])}
              />
            </div>
          </div>
        </Section>

        {/* ---------------------------------------------------------------- Aşama 4 */}
        <section id="asama4" aria-labelledby="asama4-title" className="rounded-xl border-2 border-rose-200 bg-white shadow-sm">
          <div className="rounded-t-xl bg-rose-50 px-5 py-4">
            <p className="text-xs font-semibold uppercase tracking-wide text-rose-700">Aşama 4 · ürün + sorun birlikte</p>
            <h2 id="asama4-title" className="mt-1 text-lg font-semibold text-rose-900">
              {p4.achieved ? "%5 ortak hata hedefi sağlandı" : `%${p4.target_error * 100} ortak hata hedefi sağlanamadı`}
            </h2>
            <p className="mt-1 text-sm text-rose-900">{p4.conclusion}</p>
          </div>
          <div className="space-y-6 p-5">
            <div className="grid gap-6 lg:grid-cols-2">
              <ChartBox
                title="Eski ürün politikasının otomatik kısmında hata"
                caption="Aynı kayıtlarda: ürün hatası (yeşil) %5'in altında, ürün + sorun hatası (kırmızı) ~%44."
              >
                <BarChart data={p4.old_product_policy_by_year} margin={{ top: 10, right: 8, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke="#e2e8f0" vertical={false} />
                  <XAxis dataKey="year" tick={{ fontSize: 12 }} />
                  <YAxis domain={[0, 0.5]} tickFormatter={pctTick} tick={{ fontSize: 12 }} width={44} />
                  <Tooltip formatter={tip} />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <ReferenceLine y={0.05} stroke={C.amber} strokeDasharray="6 4" label={{ value: "hedef %5", position: "insideTopRight", fontSize: 11, fill: C.amber }} />
                  <Bar dataKey="product_error" name="Yalnız ürün hatası" fill={C.teal} />
                  <Bar dataKey="joint_error" name="Ürün + sorun hatası" fill={C.rose} />
                </BarChart>
              </ChartBox>
              <div className="space-y-4">
                <Table
                  caption={`Eşik seçimi, 2021 doğrulaması (VAL-B, ${fmtNum(p4.val_B_rows)} kayıt)`}
                  head={["Yöntem", "Eşik bulundu mu", "Otomatik pay"]}
                  rows={p4.selection_val_B.map((s) => [s.method, s.threshold_found ? "Evet" : "Hayır", fmtPct(s.auto_share_val_B)])}
                />
                <Table
                  caption="VAL-B'de en emin kayıtlarda gözlenen ortak hata"
                  head={["Yöntem", "En emin 30", "100", "1.000", "%5"]}
                  rows={p4.most_confident_error_val_B.map((m) => [m.method, fmtPct(m.top_30), fmtPct(m.top_100), fmtPct(m.top_1000), fmtPct(m.top_5pct)])}
                />
                <p className="text-xs text-slate-600">
                  En emin %5'teki {fmtNum(p4.top5pct_errors.n_wrong)} hatanın {fmtNum(p4.top5pct_errors.issue_wrong_product_right)}'inde
                  ürün doğru, sorun yanlış. Darboğaz sorun sınıflandırması.
                </p>
              </div>
            </div>
            <p className="rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-700">
              Sonuç (Aşama 5 tasarımı): ürün güvenilirse yalnızca ürün kuyruğuna otomatik atanır; sorunu her zaman uzman
              seçer. Bu ekran ve backend sorun etiketini hiçbir zaman otomatik kesinleştirmez.
            </p>
          </div>
        </section>

        {/* ---------------------------------------------------------------- Aşama 1 */}
        <Section id="asama1" kicker="Aşama 1 · veri v2" title="Ürün modeli (kalibrasyonsuz)" note={R.phase1_product_model.model}>
          <div className="grid gap-6 lg:grid-cols-2">
            <div className="space-y-4">
              <Table
                caption="Zaman bölmesi ve rastgele bölme"
                head={["Bölme", "Accuracy", "Macro-F1", "ECE"]}
                rows={[
                  ["Zaman (2017–20 → 2022–25)", ...metricRow(R.phase1_product_model.time_split)],
                  ["Rastgele (aynı boyutlar)", ...metricRow(R.phase1_product_model.random_split)],
                ]}
              />
              <Table
                caption="Test yıllarına göre accuracy (zaman bölmesi)"
                head={R.phase1_product_model.accuracy_by_year.map((y) => y.year)}
                rows={[R.phase1_product_model.accuracy_by_year.map((y) => fmtDec3(y.accuracy))]}
              />
              <Table
                caption="Sorun modeli, doğru ürün verildiğinde (Aşama 3, test)"
                head={["Yıl", "Sorun accuracy", "İki aşamalı ortak accuracy"]}
                rows={R.phase3_issue_model.by_year.map((y) => [y.year, fmtDec3(y.issue_accuracy), fmtDec3(y.joint_accuracy)])}
              />
            </div>
            <ChartBox title="Sınıf bazında F1 (test)" caption="Az örnekli sınıflar (bireysel kredi, taşıt kredisi) en zayıf." height={320}>
              <BarChart data={R.phase1_product_model.per_class} layout="vertical" margin={{ left: 8, right: 16 }}>
                <CartesianGrid horizontal={false} stroke="#e2e8f0" />
                <XAxis type="number" domain={[0, 1]} tick={{ fontSize: 12 }} />
                <YAxis type="category" dataKey="product" width={118} tick={{ fontSize: 12 }} />
                <Tooltip formatter={(v) => fmtDec3(Number(v))} />
                <Bar dataKey="f1" name="F1" fill={C.navy} radius={[0, 4, 4, 0]} />
              </BarChart>
            </ChartBox>
          </div>
        </Section>

        {/* ---------------------------------------------------------------- Ayrı deney */}
        <Section
          id="yeniden-kalibrasyon"
          kicker="Aşama 5 · ayrı deney, backend'de kullanılmıyor"
          title={`Genişletilmiş 2021 ile yeniden kalibrasyon (eşik ${fmtDec2(R.recalibration_experiment.threshold)})`}
          note={R.recalibration_experiment.note}
        >
          <Table
            caption="Otomatik pay / ürün hatası, test yılları"
            head={["Yıl", "Baseline 0,83", "Yeniden kalibre"]}
            rows={R.recalibration_experiment.by_year.map((y) => [
              y.year,
              `${fmtPct(y.baseline_auto_share)} / ${fmtPct(y.baseline_error)}`,
              `${fmtPct(y.recal_auto_share)} / ${fmtPct(y.recal_error)}`,
            ])}
          />
        </Section>

        <Card title="Raporlar ve kaynak dosyalar">
          <ul className="grid gap-1 text-sm sm:grid-cols-2">
            {R.reports.map((r) => (
              <li key={r.path}>
                <a className="text-teal-700 hover:underline" href={REPO + r.path} target="_blank" rel="noreferrer noopener">
                  {r.title}
                </a>{" "}
                <span className="text-xs text-slate-400">{r.path}</span>
              </li>
            ))}
          </ul>
          <details className="mt-3 text-xs text-slate-500">
            <summary className="cursor-pointer">JSON kaynakları ve SHA256</summary>
            <ul className="mt-2 space-y-0.5 font-mono">
              {R.sources.map((s) => (
                <li key={s.path} className="break-all">
                  {s.path} · {s.sha256.slice(0, 12)}…
                </li>
              ))}
            </ul>
          </details>
        </Card>
      </div>
    </>
  );
}

function metricRow(m: { accuracy: number; macro_f1: number; ece: number }) {
  return [fmtDec3(m.accuracy), fmtDec3(m.macro_f1), fmtDec3(m.ece)];
}

function LiveModelStrip() {
  const info = useModelInfo();
  return (
    <Card title="Çalışan model (canlı)" subtitle="GET /model/info · bu backend'de yüklü model">
      {info.isPending ? (
        <Spinner />
      ) : info.isError ? (
        <ErrorBox error={info.error} />
      ) : (
        <p className="text-sm text-slate-700">
          Sürüm <span className="font-mono text-navy-900">{info.data.model_version}</span> · ürün eşiği{" "}
          <strong>{fmtDec2(info.data.product_threshold)}</strong> · {info.data.products.length} ürün sınıfı.{" "}
          <span className="text-slate-500">
            Aşağıdaki ölçümler, bu modelin üretildiği deney hattının (veri v2, isotonic, eşik 0,83) test sonuçlarıdır.
          </span>
        </p>
      )}
    </Card>
  );
}

function Section({ id, kicker, title, note, children }: { id: string; kicker: string; title: string; note?: string; children: ReactNode }) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <p className="text-xs font-semibold uppercase tracking-wide text-teal-700">{kicker}</p>
      <h2 id={`${id}-title`} className="mt-1 text-lg font-semibold text-navy-900">
        {title}
      </h2>
      {note && <p className="mt-1 text-sm text-slate-600">{note}</p>}
      <div className="mt-4">{children}</div>
    </section>
  );
}

function ChartBox({ title, caption, children, height = 260 }: { title: string; caption?: string; children: ReactNode; height?: number }) {
  return (
    <figure className="min-w-0">
      <figcaption className="mb-2">
        <p className="text-sm font-medium text-slate-800">{title}</p>
        {caption && <p className="text-xs text-slate-500">{caption}</p>}
      </figcaption>
      <div style={{ height }}>
        <ResponsiveContainer width="100%" height="100%">
          {children as ReactElement}
        </ResponsiveContainer>
      </div>
    </figure>
  );
}

function Table({ caption, head, rows }: { caption: string; head: ReactNode[]; rows: ReactNode[][] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <caption className="mb-1 text-left text-xs font-semibold text-slate-600">{caption}</caption>
        <thead>
          <tr className="border-b border-slate-200 text-left text-xs text-slate-500">
            {head.map((h, i) => (
              <th key={i} className={`py-1.5 pr-3 font-medium ${i > 0 ? "text-right" : ""}`}>
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} className="border-b border-slate-100 last:border-0">
              {r.map((c, j) => (
                <td key={j} className={`py-1.5 pr-3 ${j > 0 ? "text-right tabular-nums" : "text-slate-800"}`}>
                  {c}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
