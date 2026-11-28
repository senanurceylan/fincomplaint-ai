import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api/endpoints";
import { qk, useModelInfo, useQueueCounts } from "../api/queries";
import type { ComplaintSummary } from "../api/types";
import { useAuth } from "../auth/context";
import { EmptyState, ErrorBox, Spinner } from "../components/Feedback";
import { PageHeader } from "../components/Layout";
import { Card, Stat, StatusBadge } from "../components/ui";
import { fmtDate, fmtDec2, fmtNum, SOURCE_LABELS } from "../lib/format";

export function DashboardPage() {
  const { user } = useAuth();
  const isReviewer = user?.role === "expert" || user?.role === "admin";
  const canSubmit = user?.role === "intake" || user?.role === "admin";
  return (
    <>
      <PageHeader
        title="Dashboard"
        description="Canlı operasyon: bu backend'in veritabanındaki şikâyetler. Deney ölçümleri Model İzleme ekranındadır."
      >
        <span className="inline-flex items-center gap-1.5 rounded-full bg-teal-50 px-3 py-1 text-xs font-medium text-teal-800 ring-1 ring-teal-200">
          <span className="h-1.5 w-1.5 rounded-full bg-teal-500" /> Canlı veri
        </span>
      </PageHeader>
      <div className="space-y-6">
        <ModelCard />
        {isReviewer && <ReviewerOverview />}
        {canSubmit && <MySubmissions />}
      </div>
    </>
  );
}

function ModelCard() {
  const info = useModelInfo();
  return (
    <Card title="Model sürümü ve ürün eşiği" subtitle="GET /model/info">
      {info.isPending ? (
        <Spinner />
      ) : info.isError ? (
        <ErrorBox error={info.error} onRetry={() => info.refetch()} />
      ) : (
        <div className="grid gap-4 md:grid-cols-[repeat(3,minmax(0,1fr))_2fr]">
          <div>
            <p className="text-xs uppercase tracking-wide text-slate-500">Model sürümü</p>
            <p className="mt-1 break-all font-mono text-sm text-navy-900">{info.data.model_version}</p>
          </div>
          <div>
            <p className="text-xs uppercase tracking-wide text-slate-500">Ürün güven eşiği</p>
            <p className="mt-1 text-2xl font-semibold text-teal-700">{fmtDec2(info.data.product_threshold)}</p>
          </div>
          <div>
            <p className="text-xs uppercase tracking-wide text-slate-500">Sınıflar</p>
            <p className="mt-1 text-sm text-slate-700">
              {info.data.products.length} ürün ·{" "}
              {Object.values(info.data.issue_classes).reduce((a, l) => a + l.length, 0)} sorun sınıfı
            </p>
          </div>
          <div className="rounded-lg bg-navy-50 p-3 text-xs leading-relaxed text-navy-900">
            <p>{info.data.product_policy}</p>
            <p className="mt-1 font-medium">{info.data.scope}</p>
          </div>
        </div>
      )}
    </Card>
  );
}

function ReviewerOverview() {
  const counts = useQueueCounts();
  const info = useModelInfo();
  if (counts.isPending) return <Spinner />;
  if (counts.isError) return <ErrorBox error={counts.error} onRetry={() => counts.refetch()} />;
  const c = counts.data;
  const products = info.data?.products ?? Object.keys(c.issue_review_by_product);
  const rows = products
    .map((p) => ({ product: p, count: c.issue_review_by_product[p] ?? 0 }))
    .sort((a, b) => b.count - a.count);
  const issueTotal = rows.reduce((a, r) => a + r.count, 0);
  return (
    <>
      <div className="grid gap-4 sm:grid-cols-3">
        <Stat
          label="Uzman ürün inceleme kuyruğu"
          value={fmtNum(c.product_review)}
          tone="amber"
          hint="Ürün güveni eşiğin altında kalanlar"
        />
        <Stat label="Sorun seçimi bekleyen" value={fmtNum(issueTotal)} tone="navy" hint="Tüm ürün kuyruklarında" />
        <Stat label="Tamamlanan şikâyet" value={fmtNum(c.completed)} tone="teal" hint="Uzman sorunu seçti" />
      </div>
      <Card
        title="Ürünlere göre sorun inceleme kuyrukları"
        subtitle="GET /queues · 30 sn'de bir yenilenir"
        action={
          <Link to="/inceleme" className="text-sm font-medium text-teal-700 hover:underline">
            İncelemeye git →
          </Link>
        }
      >
        {issueTotal === 0 && c.product_review === 0 ? (
          <EmptyState title="Bekleyen şikâyet yok">Yeni şikâyetler Şikâyet Analizi ekranından kaydedilir.</EmptyState>
        ) : (
          <div className="grid gap-6 lg:grid-cols-[3fr_2fr]">
            <div className="h-72" aria-label="Ürün kuyruklarındaki şikâyet sayıları grafiği">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={rows} layout="vertical" margin={{ left: 8, right: 16 }}>
                  <CartesianGrid horizontal={false} stroke="#e2e8f0" />
                  <XAxis type="number" allowDecimals={false} tick={{ fontSize: 12, fill: "#64748b" }} />
                  <YAxis type="category" dataKey="product" width={120} tick={{ fontSize: 12, fill: "#334155" }} />
                  <Tooltip formatter={(v) => [fmtNum(Number(v)), "Sorun seçimi bekleyen"]} />
                  <Bar dataKey="count" fill="#0d9488" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-left text-xs uppercase tracking-wide text-slate-500">
                  <th className="py-2">Kuyruk</th>
                  <th className="py-2 text-right">Bekleyen</th>
                </tr>
              </thead>
              <tbody>
                <tr className="border-b border-slate-100">
                  <td className="py-2">
                    <Link className="font-medium text-amber-800 hover:underline" to="/inceleme?kuyruk=urun-inceleme">
                      Uzman ürün incelemesi
                    </Link>
                  </td>
                  <td className="py-2 text-right tabular-nums">{fmtNum(c.product_review)}</td>
                </tr>
                {rows.map((r) => (
                  <tr key={r.product} className="border-b border-slate-100 last:border-0">
                    <td className="py-2">
                      <Link
                        className="text-navy-800 hover:underline"
                        to={`/inceleme?kuyruk=${encodeURIComponent(r.product)}`}
                      >
                        {r.product}
                      </Link>
                    </td>
                    <td className="py-2 text-right tabular-nums">{fmtNum(r.count)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  );
}

function MySubmissions() {
  const q = useQuery({ queryKey: qk.myComplaints(0), queryFn: () => api.myComplaints(50, 0) });
  return (
    <Card
      title="Gönderdiğim şikâyetler"
      subtitle="GET /complaints/mine · son 50 kayıt, yalnızca durum bilgisi (metin ve uzman geçmişi gösterilmez)"
      action={
        <Link to="/analiz" className="text-sm font-medium text-teal-700 hover:underline">
          Yeni şikâyet →
        </Link>
      }
    >
      {q.isPending ? (
        <Spinner />
      ) : q.isError ? (
        <ErrorBox error={q.error} onRetry={() => q.refetch()} />
      ) : q.data.length === 0 ? (
        <EmptyState title="Henüz şikâyet göndermediniz" />
      ) : (
        <SubmissionTable rows={q.data} />
      )}
    </Card>
  );
}

function SubmissionTable({ rows }: { rows: ComplaintSummary[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] text-sm">
        <thead>
          <tr className="border-b border-slate-200 text-left text-xs uppercase tracking-wide text-slate-500">
            <th className="py-2 pr-3">No</th>
            <th className="py-2 pr-3">Dış referans</th>
            <th className="py-2 pr-3">Durum</th>
            <th className="py-2 pr-3">Ürün kuyruğu</th>
            <th className="py-2 pr-3">Ürünü belirleyen</th>
            <th className="py-2">Gönderim</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id} className="border-b border-slate-100 last:border-0">
              <td className="py-2 pr-3 font-mono text-xs">#{r.id}</td>
              <td className="py-2 pr-3 text-slate-600">{r.external_ref ?? "—"}</td>
              <td className="py-2 pr-3">
                <StatusBadge status={r.status} />
              </td>
              <td className="py-2 pr-3">{r.queue_product ?? "—"}</td>
              <td className="py-2 pr-3 text-slate-600">{r.product_source ? SOURCE_LABELS[r.product_source] : "—"}</td>
              <td className="py-2 text-slate-600">{fmtDate(r.created_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
