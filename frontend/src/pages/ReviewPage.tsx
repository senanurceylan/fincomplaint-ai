import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../api/endpoints";
import { qk, useModelInfo, useQueueCounts } from "../api/queries";
import type { ComplaintSummary } from "../api/types";
import { EmptyState, ErrorBox, Spinner } from "../components/Feedback";
import { PageHeader } from "../components/Layout";
import { Card, StatusBadge } from "../components/ui";
import { fmtDate, fmtNum, SOURCE_LABELS } from "../lib/format";
import { ComplaintPanel } from "./review/ComplaintPanel";

export const PRODUCT_REVIEW_KEY = "urun-inceleme";
const PAGE = 20;

export function ReviewPage() {
  const [params, setParams] = useSearchParams();
  const queue = params.get("kuyruk") || PRODUCT_REVIEW_KEY;
  const includeCompleted = params.get("tamamlanan") === "1";
  const selected = Number(params.get("sikayet")) || null;

  function update(next: Record<string, string | null>) {
    const p = new URLSearchParams(params);
    for (const [k, v] of Object.entries(next)) {
      if (v === null) p.delete(k);
      else p.set(k, v);
    }
    setParams(p);
  }

  return (
    <>
      <PageHeader
        title="Uzman İnceleme"
        description="Ürünü belirsiz şikâyetlerde ürünü onaylayın ya da düzeltin; ürün kuyruklarında nihai sorunu seçin. Sorun hiçbir zaman otomatik kesinleşmez."
      />
      <div className="grid items-start gap-6 xl:grid-cols-[240px_minmax(0,1fr)_minmax(0,1.25fr)]">
        <QueueNav queue={queue} onSelect={(q) => update({ kuyruk: q, sikayet: null })} />
        <div className="min-w-0">
          <QueueList
            key={`${queue}-${includeCompleted}`}
            queue={queue}
            includeCompleted={includeCompleted}
            selected={selected}
            onSelect={(id) => {
              update({ sikayet: String(id) });
              // Dar ekranda ayrıntı listenin altında: seçince oraya kaydır
              if (typeof window !== "undefined" && window.innerWidth < 1280) {
                requestAnimationFrame(() => document.getElementById("sikayet-detay")?.scrollIntoView?.({ behavior: "smooth" }));
              }
            }}
            onToggleCompleted={(v) => update({ tamamlanan: v ? "1" : null, sikayet: null })}
          />
        </div>
        <div className="min-w-0 scroll-mt-20" id="sikayet-detay">
          {selected ? (
            <ComplaintPanel key={selected} id={selected} />
          ) : (
            <EmptyState title="Bir şikâyet seçin">Ayrıntılar, karar formları ve işlem geçmişi burada görünür.</EmptyState>
          )}
        </div>
      </div>
    </>
  );
}

function QueueNav({ queue, onSelect }: { queue: string; onSelect: (q: string) => void }) {
  const counts = useQueueCounts();
  const info = useModelInfo();
  const products = info.data?.products ?? [];
  const item = (key: string, label: string, n: number | undefined, tone: string) => (
    <button
      key={key}
      type="button"
      onClick={() => onSelect(key)}
      aria-current={queue === key ? "page" : undefined}
      className={`flex w-full items-center justify-between gap-2 rounded-lg px-3 py-2 text-left text-sm transition ${
        queue === key ? "bg-navy-800 text-white" : "text-slate-700 hover:bg-slate-100"
      }`}
    >
      <span className="truncate">{label}</span>
      <span
        className={`rounded-full px-2 py-0.5 text-xs tabular-nums ${queue === key ? "bg-white/15 text-white" : tone}`}
      >
        {n === undefined ? "…" : fmtNum(n)}
      </span>
    </button>
  );
  return (
    <Card title="Kuyruklar" subtitle="GET /queues">
      {counts.isError && <ErrorBox error={counts.error} />}
      {info.isError && <ErrorBox error={info.error} />}
      <nav aria-label="İnceleme kuyrukları" className="space-y-1">
        {item(PRODUCT_REVIEW_KEY, "Ürün incelemesi", counts.data?.product_review, "bg-amber-100 text-amber-800")}
        <p className="px-3 pb-1 pt-3 text-[11px] font-semibold uppercase tracking-wide text-slate-400">
          Ürün kuyrukları (sorun seçimi)
        </p>
        {info.isPending && <Spinner />}
        {products.map((p) => item(p, p, counts.data ? (counts.data.issue_review_by_product[p] ?? 0) : undefined, "bg-slate-100 text-slate-700"))}
      </nav>
      {counts.data && (
        <p className="mt-4 border-t border-slate-100 pt-3 text-xs text-slate-500">
          Tamamlanan: <strong className="text-teal-700">{fmtNum(counts.data.completed)}</strong>
        </p>
      )}
    </Card>
  );
}

function QueueList({
  queue,
  includeCompleted,
  selected,
  onSelect,
  onToggleCompleted,
}: {
  queue: string;
  includeCompleted: boolean;
  selected: number | null;
  onSelect: (id: number) => void;
  onToggleCompleted: (v: boolean) => void;
}) {
  const [offset, setOffset] = useState(0);
  const isProductReview = queue === PRODUCT_REVIEW_KEY;
  const q = useQuery({
    queryKey: isProductReview ? qk.productReviewQueue(offset) : qk.productQueue(queue, includeCompleted, offset),
    queryFn: () =>
      isProductReview ? api.productReviewQueue(PAGE, offset) : api.productQueue(queue, includeCompleted, PAGE, offset),
  });
  return (
    <Card
      title={isProductReview ? "Uzman ürün inceleme kuyruğu" : `${queue} kuyruğu`}
      subtitle={isProductReview ? "GET /review/product-queue" : `GET /queues/${queue}`}
      action={
        !isProductReview && (
          <label className="flex items-center gap-2 text-xs text-slate-600">
            <input
              type="checkbox"
              checked={includeCompleted}
              onChange={(e) => onToggleCompleted(e.target.checked)}
              className="accent-teal-600"
            />
            Tamamlananları da göster
          </label>
        )
      }
    >
      {q.isPending ? (
        <Spinner />
      ) : q.isError ? (
        <ErrorBox error={q.error} onRetry={() => q.refetch()} />
      ) : q.data.length === 0 ? (
        <EmptyState title={offset > 0 ? "Bu sayfada kayıt yok" : "Kuyruk boş"}>
          {isProductReview ? "Ürün incelemesi bekleyen şikâyet yok." : "Bu üründe sorun seçimi bekleyen şikâyet yok."}
        </EmptyState>
      ) : (
        <QueueTable rows={q.data} selected={selected} onSelect={onSelect} />
      )}
      <div className="mt-3 flex items-center justify-between text-sm">
        <button
          type="button"
          className="rounded px-2 py-1 text-navy-700 hover:bg-slate-100 disabled:text-slate-300"
          disabled={offset === 0}
          onClick={() => setOffset(Math.max(0, offset - PAGE))}
        >
          ← Önceki
        </button>
        <span className="text-xs text-slate-500">
          {q.data && q.data.length > 0 ? `${offset + 1}–${offset + q.data.length}` : "—"}
        </span>
        <button
          type="button"
          className="rounded px-2 py-1 text-navy-700 hover:bg-slate-100 disabled:text-slate-300"
          disabled={!q.data || q.data.length < PAGE}
          onClick={() => setOffset(offset + PAGE)}
        >
          Sonraki →
        </button>
      </div>
    </Card>
  );
}

function QueueTable({
  rows,
  selected,
  onSelect,
}: {
  rows: ComplaintSummary[];
  selected: number | null;
  onSelect: (id: number) => void;
}) {
  return (
    <ul className="divide-y divide-slate-100" aria-label="Kuyruktaki şikâyetler">
      {rows.map((r) => (
        <li key={r.id}>
          <button
            type="button"
            onClick={() => onSelect(r.id)}
            aria-current={selected === r.id ? "true" : undefined}
            className={`flex w-full flex-col gap-1 rounded-lg px-3 py-2.5 text-left transition ${
              selected === r.id ? "bg-teal-50 ring-1 ring-teal-300" : "hover:bg-slate-50"
            }`}
          >
            <span className="flex items-center justify-between gap-2">
              <span className="font-mono text-sm font-semibold text-navy-900">#{r.id}</span>
              <StatusBadge status={r.status} />
            </span>
            <span className="flex flex-wrap gap-x-3 text-xs text-slate-500">
              <span>{r.external_ref ?? "dış ref. yok"}</span>
              {r.product_source && <span>Ürün: {SOURCE_LABELS[r.product_source]}</span>}
              {r.final_issue && <span className="text-emerald-700">Sorun seçildi</span>}
              <span>{fmtDate(r.created_at)}</span>
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}
