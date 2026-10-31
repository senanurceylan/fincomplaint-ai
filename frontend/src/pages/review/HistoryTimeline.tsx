import { useQuery } from "@tanstack/react-query";
import { api } from "../../api/endpoints";
import { qk } from "../../api/queries";
import type { EventOut, HistoryOut } from "../../api/types";
import { ErrorBox, Spinner } from "../../components/Feedback";
import { Card } from "../../components/ui";
import { EVENT_LABELS, fmtDate, fmtDec2, fmtPct } from "../../lib/format";

export function HistoryTimeline({ id }: { id: number }) {
  const q = useQuery({ queryKey: qk.history(id), queryFn: () => api.history(id) });
  return (
    <Card title="İşlem geçmişi" subtitle={`GET /complaints/${id}/history · yalnızca eklenen kayıtlar`}>
      {q.isPending ? (
        <Spinner />
      ) : q.isError ? (
        <ErrorBox error={q.error} onRetry={() => q.refetch()} />
      ) : (
        <History h={q.data} />
      )}
    </Card>
  );
}

function actorName(h: HistoryOut, id: number | null) {
  if (id === null) return "Sistem / model";
  return h.actors[String(id)] ?? `kullanıcı #${id}`;
}

function eventDetail(e: EventOut): string | null {
  const d = e.data as Record<string, unknown>;
  switch (e.event_type) {
    case "MODEL_PREDICTION":
      return `${d.product} · kalibre güven ${fmtPct(Number(d.confidence))} · eşik ${fmtDec2(Number(d.threshold))} · ${d.decision}`;
    case "AUTO_ASSIGNED_TO_PRODUCT_QUEUE":
      return `Kuyruk: ${d.queue_product}`;
    case "ISSUE_SUGGESTIONS_RECOMPUTED":
      return `${d.product}: ${(d.suggestions as string[] | undefined)?.join(" · ") ?? ""}`;
    case "PRODUCT_CONFIRMED":
    case "PRODUCT_CORRECTED":
      return `Model: ${d.model_value ?? "—"} · önceki: ${d.previous ?? "—"} → yeni: ${d.new}`;
    case "ISSUE_SELECTED":
      return `${d.issue} · ${d.suggestion_rank ? `öneri sırası ${d.suggestion_rank}` : "Top-3 dışından"}`;
    case "COMPLETED":
      return `${d.product} / ${d.issue}`;
    default:
      return null;
  }
}

function History({ h }: { h: HistoryOut }) {
  return (
    <div className="space-y-6">
      <ol className="relative space-y-4 border-l border-slate-200 pl-5" aria-label="Olaylar">
        {h.events.map((e) => (
          <li key={e.id} className="relative">
            <span
              className={`absolute -left-[26px] top-1 h-3 w-3 rounded-full ring-4 ring-white ${
                e.actor_id === null ? "bg-slate-400" : "bg-teal-500"
              }`}
              aria-hidden
            />
            <p className="text-sm font-medium text-slate-800">{EVENT_LABELS[e.event_type] ?? e.event_type}</p>
            <p className="text-xs text-slate-500">
              {fmtDate(e.created_at)} · {actorName(h, e.actor_id)}
            </p>
            {eventDetail(e) && <p className="mt-0.5 text-xs text-slate-600">{eventDetail(e)}</p>}
          </li>
        ))}
      </ol>

      {h.reviews.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[520px] text-xs">
            <caption className="mb-1 text-left text-xs font-semibold text-slate-600">Uzman kararları</caption>
            <thead>
              <tr className="border-b border-slate-200 text-left text-slate-500">
                <th className="py-1.5 pr-2">Aşama</th>
                <th className="py-1.5 pr-2">İşlem</th>
                <th className="py-1.5 pr-2">Model önerisi</th>
                <th className="py-1.5 pr-2">Yeni değer</th>
                <th className="py-1.5 pr-2">Öneri sırası</th>
                <th className="py-1.5 pr-2">Uzman</th>
                <th className="py-1.5">Not</th>
              </tr>
            </thead>
            <tbody>
              {h.reviews.map((r) => (
                <tr key={r.id} className="border-b border-slate-100 align-top last:border-0">
                  <td className="py-1.5 pr-2">{r.stage === "PRODUCT" ? "Ürün" : "Sorun"}</td>
                  <td className="py-1.5 pr-2">{{ CONFIRM: "Onay", CORRECT: "Düzeltme", SELECT: "Seçim" }[r.action]}</td>
                  <td className="py-1.5 pr-2">{r.model_value ?? "—"}</td>
                  <td className="py-1.5 pr-2 font-medium">{r.new_value}</td>
                  <td className="py-1.5 pr-2">{r.stage === "ISSUE" ? (r.suggestion_rank ?? "Top-3 dışı") : "—"}</td>
                  <td className="py-1.5 pr-2">{actorName(h, r.reviewer_id)}</td>
                  <td className="py-1.5 text-slate-600">{r.note ?? ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div>
        <p className="mb-1 text-xs font-semibold text-slate-600">Model çıktıları (değişmez kayıt)</p>
        <ul className="space-y-1 text-xs text-slate-600">
          {h.predictions.map((p) => (
            <li key={p.id}>
              <span className="font-mono">{p.trigger === "SUBMISSION" ? "Gönderim" : "Ürün değişikliği"}</span> ·{" "}
              {fmtDate(p.created_at)} ·{" "}
              {p.product ? `${p.product} (${fmtPct(p.product_confidence)}) · ` : ""}
              öneriler {p.issue_suggestions_for}: {p.issue_suggestions.map((s) => s.issue).join(" · ")}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
