import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../../api/endpoints";
import { qk, useModelInfo } from "../../api/queries";
import type { ComplaintOut } from "../../api/types";
import { ErrorBox, Spinner } from "../../components/Feedback";
import { IssueSuggestionList, ISSUE_SCORE_NOTE } from "../../components/IssueSuggestions";
import { Button, Card, DecisionBadge, StatusBadge } from "../../components/ui";
import { fmtDate, fmtDec2, fmtPct, SOURCE_LABELS } from "../../lib/format";
import { HistoryTimeline } from "./HistoryTimeline";

export function ComplaintPanel({ id }: { id: number }) {
  const q = useQuery({ queryKey: qk.complaint(id), queryFn: () => api.complaint(id) });
  const info = useModelInfo();
  if (q.isPending) return <Spinner label="Şikâyet yükleniyor…" />;
  if (q.isError) return <ErrorBox error={q.error} onRetry={() => q.refetch()} />;
  const c = q.data;
  const completed = c.status === "COMPLETED";
  return (
    <div className="space-y-6">
      <Card
        title={
          <span className="flex flex-wrap items-center gap-2">
            Şikâyet <span className="font-mono">#{c.id}</span> <StatusBadge status={c.status} />
          </span>
        }
        subtitle={`${c.external_ref ? `Dış ref. ${c.external_ref} · ` : ""}Gönderim ${fmtDate(c.created_at)}`}
      >
        <dl className="grid gap-3 text-sm sm:grid-cols-2">
          <div>
            <dt className="text-xs text-slate-500">Model ürün tahmini (gönderimde)</dt>
            <dd className="mt-0.5 font-medium text-navy-900">
              {c.model_product ?? "—"}{" "}
              <span className="font-normal text-slate-500">· kalibre güven {fmtPct(c.model_product_confidence)}</span>
            </dd>
            {c.model_decision && (
              <dd className="mt-1">
                <DecisionBadge decision={c.model_decision} />
              </dd>
            )}
          </div>
          <div>
            <dt className="text-xs text-slate-500">Güncel ürün kuyruğu</dt>
            <dd className="mt-0.5 font-medium text-navy-900">
              {c.queue_product ?? "Belirlenmedi"}
              {c.product_source && (
                <span className="font-normal text-slate-500"> · {SOURCE_LABELS[c.product_source]}</span>
              )}
            </dd>
            <dt className="mt-2 text-xs text-slate-500">Nihai sorun (uzman)</dt>
            <dd className="mt-0.5 font-medium text-navy-900">{c.final_issue ?? "Seçilmedi"}</dd>
          </div>
        </dl>
        <div className="mt-4">
          <p className="text-xs font-medium text-slate-500">Şikâyet metni</p>
          <div className="mt-1 max-h-60 overflow-y-auto whitespace-pre-wrap rounded-lg bg-slate-50 p-3 text-sm leading-relaxed text-slate-800">
            {c.narrative ?? "Metin bu rol için gösterilmez."}
          </div>
        </div>
      </Card>

      {completed ? (
        <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">
          <p className="font-semibold">Bu şikâyet tamamlandı ve kilitli.</p>
          <p className="mt-1">
            Ürün ({c.queue_product}) ve sorun ({c.final_issue}) {fmtDate(c.completed_at)} tarihinde kesinleşti. Tamamlanan
            kayıtlar düzenlenemez; backend de bu istekleri 409 ile reddeder.
          </p>
        </div>
      ) : info.isPending ? (
        <Spinner />
      ) : info.isError ? (
        <ErrorBox error={info.error} />
      ) : (
        <>
          <ProductDecision c={c} products={info.data.products} threshold={info.data.product_threshold} />
          <IssueDecision c={c} issueClasses={c.queue_product ? (info.data.issue_classes[c.queue_product] ?? []) : []} />
        </>
      )}

      <HistoryTimeline id={c.id} />
    </div>
  );
}

function useAfterDecision(id: number) {
  const qc = useQueryClient();
  return {
    onSuccess: (c: ComplaintOut) => {
      qc.setQueryData(qk.complaint(id), c);
      qc.invalidateQueries({ queryKey: ["queue"] });
      qc.invalidateQueries({ queryKey: qk.queueCounts });
      qc.invalidateQueries({ queryKey: qk.history(id) });
    },
    // 409 gibi çakışmalarda (ör. başka uzman tamamladı) güncel durumu yeniden al
    onError: () => {
      qc.invalidateQueries({ queryKey: qk.complaint(id) });
      qc.invalidateQueries({ queryKey: qk.history(id) });
    },
  };
}

function ProductDecision({ c, products, threshold }: { c: ComplaintOut; products: string[]; threshold: number }) {
  const initial = c.queue_product ?? c.model_product ?? products[0] ?? "";
  const [product, setProduct] = useState(initial);
  const [note, setNote] = useState("");
  const handlers = useAfterDecision(c.id);
  const m = useMutation({
    mutationFn: () => api.decideProduct(c.id, { product, note: note.trim() || null }),
    ...handlers,
  });
  const needsPreview = !!product && product !== c.current_issue_suggestions_for;
  const preview = useQuery({
    queryKey: qk.issuePreview(c.id, product),
    queryFn: () => api.issuePreview(c.id, product),
    enabled: needsPreview,
  });
  const unchanged = product === c.queue_product;
  const isConfirm = product === c.model_product;
  const pending = c.status === "NEEDS_PRODUCT_REVIEW";

  return (
    <Card
      title={pending ? "1. Ürünü belirleyin" : "Ürünü düzelt (isteğe bağlı)"}
      subtitle={`POST /complaints/${c.id}/product · eşik ${fmtDec2(threshold)} yalnızca ürün içindir`}
    >
      <div className="space-y-3">
        <div>
          <label htmlFor="product" className="block text-sm font-medium text-slate-700">
            Ürün
          </label>
          <select
            id="product"
            value={product}
            onChange={(e) => setProduct(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-teal-500 focus:ring-2 focus:ring-teal-500/30"
          >
            {products.map((p) => (
              <option key={p} value={p}>
                {p}
                {p === c.model_product ? " (model tahmini)" : ""}
              </option>
            ))}
          </select>
        </div>

        {needsPreview && (
          <div className="rounded-lg border border-sky-200 bg-sky-50/50 p-3">
            <p className="mb-2 text-xs font-medium text-sky-900">
              Önizleme (kaydedilmedi): ürün değişirse sorun önerileri bu ürünün sorun modelinden yeniden hesaplanır.
            </p>
            {preview.isPending ? (
              <Spinner label="Öneriler hesaplanıyor…" />
            ) : preview.isError ? (
              <ErrorBox error={preview.error} />
            ) : (
              <IssueSuggestionList suggestions={preview.data} forProduct={product} caption="Önizleme Top-3" />
            )}
          </div>
        )}

        <div>
          <label htmlFor="product-note" className="block text-sm font-medium text-slate-700">
            Not <span className="font-normal text-slate-500">(isteğe bağlı)</span>
          </label>
          <textarea
            id="product-note"
            rows={2}
            maxLength={2000}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-teal-500 focus:ring-2 focus:ring-teal-500/30"
          />
        </div>
        {m.isError && <ErrorBox error={m.error} />}
        <div className="flex flex-wrap items-center gap-3">
          <Button onClick={() => m.mutate()} disabled={m.isPending || !product || unchanged}>
            {m.isPending ? "Kaydediliyor…" : isConfirm ? "Ürünü onayla" : "Ürünü düzelt"}
          </Button>
          {unchanged && <span className="text-xs text-slate-500">Bu ürün zaten atanmış.</span>}
        </div>
      </div>
    </Card>
  );
}

function IssueDecision({ c, issueClasses }: { c: ComplaintOut; issueClasses: string[] }) {
  const ready = c.status === "NEEDS_ISSUE_REVIEW" && !!c.queue_product;
  const suggestions = c.current_issue_suggestions_for === c.queue_product ? c.current_issue_suggestions : [];
  const others = issueClasses.filter((i) => !suggestions.some((s) => s.issue === i));
  const [choice, setChoice] = useState<string>("");
  const [other, setOther] = useState<string>("");
  const [note, setNote] = useState("");
  const [confirming, setConfirming] = useState(false);
  const handlers = useAfterDecision(c.id);
  const issue = choice === "__other" ? other : choice;
  const m = useMutation({
    mutationFn: () => api.decideIssue(c.id, { issue, note: note.trim() || null }),
    ...handlers,
    onSettled: () => setConfirming(false),
  });

  if (!ready) {
    return (
      <Card title="2. Nihai sorun">
        <p className="text-sm text-slate-500">
          Önce ürün uzman tarafından belirlenmeli. Ürün kesinleşince o ürünün Top-3 sorun önerileri burada görünür.
        </p>
      </Card>
    );
  }

  return (
    <Card title="2. Nihai sorunu seçin" subtitle={`POST /complaints/${c.id}/issue · ${c.queue_product} sorun sınıfları`}>
      <fieldset className="space-y-2" disabled={m.isPending}>
        <legend className="mb-2 text-xs text-slate-500">
          Model önerileri yalnızca yardımcıdır. Sıralama skoru olasılık değildir.
        </legend>
        {suggestions.map((s) => (
          <label
            key={s.issue}
            className={`flex cursor-pointer items-center gap-3 rounded-lg border px-3 py-2 text-sm ${
              choice === s.issue ? "border-teal-400 bg-teal-50" : "border-slate-200 hover:bg-slate-50"
            }`}
          >
            <input
              type="radio"
              name="issue"
              value={s.issue}
              checked={choice === s.issue}
              onChange={() => setChoice(s.issue)}
              className="accent-teal-600"
            />
            <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-navy-50 text-xs font-semibold text-navy-800">
              {s.rank}
            </span>
            <span className="flex-1">{s.issue}</span>
            <span className="text-[11px] text-slate-400" title={ISSUE_SCORE_NOTE}>
              sıralama skoru {fmtDec2(s.score)}
            </span>
          </label>
        ))}
        {others.length > 0 && (
          <label
            className={`flex flex-wrap items-center gap-3 rounded-lg border px-3 py-2 text-sm ${
              choice === "__other" ? "border-teal-400 bg-teal-50" : "border-slate-200"
            }`}
          >
            <input
              type="radio"
              name="issue"
              value="__other"
              checked={choice === "__other"}
              onChange={() => setChoice("__other")}
              className="accent-teal-600"
            />
            <span>Önerilerde yok, başka sorun:</span>
            <select
              aria-label="Diğer sorun sınıfı"
              value={other}
              onChange={(e) => {
                setOther(e.target.value);
                setChoice("__other");
              }}
              className="min-w-0 flex-1 rounded-md border border-slate-300 bg-white px-2 py-1 text-sm"
            >
              <option value="">Seçin…</option>
              {others.map((i) => (
                <option key={i} value={i}>
                  {i}
                </option>
              ))}
            </select>
          </label>
        )}
        <div>
          <label htmlFor="issue-note" className="block text-sm font-medium text-slate-700">
            Not <span className="font-normal text-slate-500">(isteğe bağlı)</span>
          </label>
          <textarea
            id="issue-note"
            rows={2}
            maxLength={2000}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-teal-500 focus:ring-2 focus:ring-teal-500/30"
          />
        </div>
      </fieldset>
      {m.isError && <div className="mt-3"><ErrorBox error={m.error} /></div>}
      {!confirming ? (
        <Button className="mt-4" variant="danger" disabled={!issue || m.isPending} onClick={() => setConfirming(true)}>
          Sorunu seç ve tamamla
        </Button>
      ) : (
        <div role="alertdialog" aria-label="Sorun seçimini onayla" className="mt-4 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm">
          <p className="text-amber-900">
            <strong>{issue}</strong> nihai sorun olarak kaydedilecek ve şikâyet tamamlanacak. Tamamlanan kayıt bir daha
            düzenlenemez.
          </p>
          <div className="mt-3 flex gap-2">
            <Button variant="danger" disabled={m.isPending} onClick={() => m.mutate()}>
              {m.isPending ? "Kaydediliyor…" : "Onayla ve tamamla"}
            </Button>
            <Button variant="secondary" disabled={m.isPending} onClick={() => setConfirming(false)}>
              Vazgeç
            </Button>
          </div>
        </div>
      )}
    </Card>
  );
}
