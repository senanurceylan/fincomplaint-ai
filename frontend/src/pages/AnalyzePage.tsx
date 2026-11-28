import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "../api/endpoints";
import type { AnalysisOut, ComplaintOut } from "../api/types";
import { useAuth } from "../auth/context";
import { ErrorBox } from "../components/Feedback";
import { IssueSuggestionList } from "../components/IssueSuggestions";
import { PageHeader } from "../components/Layout";
import { Button, Card, ConfidenceBar, DecisionBadge, StatusBadge } from "../components/ui";
import { DEMO_TEXTS } from "../content/demoTexts";
import { fmtDec2, fmtPct } from "../lib/format";
import { MAX_CHARS, MAX_REF, validateNarrative } from "../lib/validation";

export function AnalyzePage() {
  const { hasRole } = useAuth();
  const canSave = hasRole("intake", "admin");
  const qc = useQueryClient();
  const [text, setText] = useState("");
  const [ref, setRef] = useState("");
  const [touched, setTouched] = useState(false);
  const [analyzedText, setAnalyzedText] = useState<string | null>(null);
  const [saved, setSaved] = useState<ComplaintOut | null>(null);

  const analyze = useMutation({
    mutationFn: (narrative: string) => api.analyze(narrative),
    onSuccess: (_d, narrative) => setAnalyzedText(narrative),
  });
  const save = useMutation({
    mutationFn: () => api.submitComplaint({ narrative: text, external_ref: ref.trim() || null }),
    onSuccess: (c) => {
      setSaved(c);
      qc.invalidateQueries({ queryKey: ["complaints", "mine"] });
      qc.invalidateQueries({ queryKey: ["queues"] });
    },
  });

  const validation = validateNarrative(text);
  const refError = ref.length > MAX_REF ? `Dış referans en fazla ${MAX_REF} karakter olabilir.` : null;
  const stale = analyze.data != null && analyzedText !== text;

  function onAnalyze(e: FormEvent) {
    e.preventDefault();
    setTouched(true);
    setSaved(null);
    save.reset();
    if (validation) return;
    analyze.mutate(text);
  }

  function applyDemo(t: string) {
    setText(t);
    setTouched(false);
    setSaved(null);
    analyze.reset();
    save.reset();
  }

  return (
    <>
      <PageHeader
        title="Şikâyet Analizi"
        description="Metni kaydetmeden analiz edin (POST /analyze). Ürün güveni eşiği geçerse şikâyet yalnızca ürün kuyruğuna atanır; nihai sorunu her zaman uzman seçer."
      />
      <div className="grid gap-6 xl:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
        <Card title="Şikâyet metni">
          <form onSubmit={onAnalyze} noValidate>
            <label htmlFor="narrative" className="sr-only">
              Şikâyet metni
            </label>
            <textarea
              id="narrative"
              value={text}
              onChange={(e) => setText(e.target.value)}
              onBlur={() => setTouched(true)}
              rows={12}
              placeholder="Müşterinin şikâyet metnini buraya yapıştırın (model İngilizce CFPB metinleriyle eğitildi)."
              aria-invalid={touched && !!validation}
              aria-describedby="narrative-help"
              className="w-full resize-y rounded-lg border border-slate-300 bg-slate-50/50 p-3 text-sm leading-relaxed outline-none focus:border-teal-500 focus:bg-white focus:ring-2 focus:ring-teal-500/30"
            />
            <div id="narrative-help" className="mt-1 flex justify-between gap-2 text-xs">
              <span className="text-rose-700" role={touched && validation ? "alert" : undefined}>
                {touched && validation}
              </span>
              <span className={text.length > MAX_CHARS ? "text-rose-700" : "text-slate-400"}>
                {text.length.toLocaleString("tr-TR")} / {MAX_CHARS.toLocaleString("tr-TR")}
              </span>
            </div>

            <div className="mt-3 rounded-lg border border-dashed border-slate-300 p-3">
              <p className="text-xs font-medium text-slate-600">
                Elle yazılmış örnek metinler <span className="font-normal text-slate-500">(gerçek şikâyet ya da ölçüm değildir)</span>
              </p>
              <div className="mt-2 flex flex-wrap gap-2">
                {DEMO_TEXTS.map((d) => (
                  <button
                    key={d.label}
                    type="button"
                    onClick={() => applyDemo(d.text)}
                    className="rounded-full bg-slate-100 px-3 py-1 text-xs text-slate-700 hover:bg-navy-50 hover:text-navy-800"
                  >
                    {d.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="mt-4 flex flex-wrap gap-2">
              <Button type="submit" disabled={analyze.isPending}>
                {analyze.isPending ? "Analiz ediliyor…" : "Kaydetmeden analiz et"}
              </Button>
              <Button
                variant="ghost"
                onClick={() => {
                  setText("");
                  setRef("");
                  setTouched(false);
                  setSaved(null);
                  analyze.reset();
                  save.reset();
                }}
              >
                Temizle
              </Button>
            </div>
          </form>
        </Card>

        <div className="space-y-6">
          {analyze.isPending && (
            <Card title="Analiz">
              <div role="status" className="space-y-3">
                <span className="sr-only">Analiz ediliyor…</span>
                <div className="h-5 w-1/2 animate-pulse rounded bg-slate-100" />
                <div className="h-3 w-full animate-pulse rounded bg-slate-100" />
                <div className="h-24 w-full animate-pulse rounded bg-slate-100" />
              </div>
            </Card>
          )}
          {analyze.isError && <ErrorBox error={analyze.error} />}
          {!analyze.data && !analyze.isPending && !analyze.isError && (
            <Card title="Analiz">
              <p className="text-sm text-slate-500">Sonuç burada görünecek. Analiz hiçbir kayıt oluşturmaz.</p>
            </Card>
          )}
          {analyze.data && !analyze.isPending && (
            <AnalysisResult a={analyze.data} stale={stale} />
          )}

          {canSave && analyze.data && !analyze.isPending && (
            <Card title="Kaydet ve kuyruğa gönder" subtitle="POST /complaints · backend metni yeniden analiz eder ve kaydeder">
              {saved ? (
                <SavedResult c={saved} />
              ) : (
                <div className="space-y-3">
                  <div>
                    <label htmlFor="ref" className="block text-sm font-medium text-slate-700">
                      Dış referans <span className="font-normal text-slate-500">(isteğe bağlı, benzersiz)</span>
                    </label>
                    <input
                      id="ref"
                      value={ref}
                      onChange={(e) => setRef(e.target.value)}
                      maxLength={MAX_REF + 10}
                      className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-teal-500 focus:ring-2 focus:ring-teal-500/30"
                    />
                    {refError && <p className="mt-1 text-xs text-rose-700">{refError}</p>}
                  </div>
                  {stale && (
                    <p className="text-sm text-amber-800">Metin değişti. Kaydetmeden önce yeniden analiz edin.</p>
                  )}
                  {save.isError && <ErrorBox error={save.error} />}
                  <Button
                    variant="danger"
                    disabled={save.isPending || stale || !!validation || !!refError}
                    onClick={() => save.mutate()}
                  >
                    {save.isPending ? "Kaydediliyor…" : "Şikâyeti kaydet"}
                  </Button>
                </div>
              )}
            </Card>
          )}
          {!canSave && analyze.data && (
            <p className="text-xs text-slate-500">
              Uzman rolü şikâyet kaydedemez; kayıt şikâyet girişi rolüyle yapılır.
            </p>
          )}
        </div>
      </div>
    </>
  );
}

function AnalysisResult({ a, stale }: { a: AnalysisOut; stale: boolean }) {
  return (
    <Card
      title="Analiz sonucu"
      subtitle={`Kaydedilmedi · model ${a.model_version}`}
      className={stale ? "opacity-60" : ""}
      action={stale ? <span className="text-xs font-medium text-amber-700">Metin değişti, sonuç güncel değil</span> : undefined}
    >
      <div className="space-y-6">
        <section aria-label="Ürün tahmini">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">1. Ürün (otomasyon yalnızca burada)</h3>
          <div className="mt-2 flex flex-wrap items-baseline justify-between gap-2">
            <p className="text-xl font-semibold text-navy-900">{a.product}</p>
            <p className="text-sm text-slate-600">
              Kalibre ürün güveni <span className="font-semibold tabular-nums text-navy-900">{fmtPct(a.product_confidence)}</span>
              {" "}· eşik {fmtDec2(a.threshold)}
            </p>
          </div>
          <div className="mt-2">
            <ConfidenceBar value={a.product_confidence} threshold={a.threshold} />
          </div>
          <div className="mt-3">
            <DecisionBadge decision={a.decision} />
          </div>
          <p className="mt-2 text-xs text-slate-500">
            {a.decision === "AUTO_ASSIGN_PRODUCT_QUEUE"
              ? "Güven eşiği geçti: kaydedilirse şikâyet bu ürünün kuyruğuna atanır. Sorun seçimi yine uzmandadır."
              : "Güven eşiğin altında: kaydedilirse ürünü uzman belirler."}
          </p>
          <table className="mt-3 w-full text-sm">
            <caption className="mb-1 text-left text-xs text-slate-500">Ürün alternatifleri (isotonic kalibre güven)</caption>
            <tbody>
              {a.product_alternatives.map((p, i) => (
                <tr key={p.product} className="border-t border-slate-100">
                  <td className="py-1.5 pr-2 text-slate-400">{i + 1}</td>
                  <td className="py-1.5">{p.product}</td>
                  <td className="py-1.5 text-right tabular-nums">{fmtPct(p.confidence)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
        <section aria-label="Sorun önerileri">
          <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
            2. Sorun (yalnızca öneri, uzman seçer)
          </h3>
          <IssueSuggestionList suggestions={a.issue_suggestions} forProduct={a.issue_suggestions_for} caption="Top-3 sorun önerisi" />
        </section>
        <p className="rounded-lg bg-navy-50 px-3 py-2 text-xs text-navy-900">{a.note}</p>
      </div>
    </Card>
  );
}

function SavedResult({ c }: { c: ComplaintOut }) {
  return (
    <div role="status" className="space-y-2 text-sm">
      <p className="font-medium text-emerald-800">Şikâyet #{c.id} kaydedildi.</p>
      <div className="flex flex-wrap items-center gap-2">
        <StatusBadge status={c.status} />
        {c.queue_product ? (
          <span>
            Ürün kuyruğu: <strong>{c.queue_product}</strong>
          </span>
        ) : (
          <span>Ürünü uzman belirleyecek.</span>
        )}
      </div>
      <p className="text-xs text-slate-500">Sorun etiketi otomatik atanmadı; uzman incelemesinde seçilecek.</p>
    </div>
  );
}
