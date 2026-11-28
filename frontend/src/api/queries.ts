import { useQuery } from "@tanstack/react-query";
import { api } from "./endpoints";

export const qk = {
  modelInfo: ["model-info"] as const,
  queueCounts: ["queues"] as const,
  myComplaints: (offset: number) => ["complaints", "mine", offset] as const,
  productReviewQueue: (offset: number) => ["queue", "product-review", offset] as const,
  productQueue: (product: string, includeCompleted: boolean, offset: number) =>
    ["queue", "product", product, includeCompleted, offset] as const,
  complaint: (id: number) => ["complaint", id] as const,
  history: (id: number) => ["complaint", id, "history"] as const,
  issuePreview: (id: number, product: string) => ["complaint", id, "preview", product] as const,
};

export function useModelInfo() {
  return useQuery({ queryKey: qk.modelInfo, queryFn: api.modelInfo, staleTime: 5 * 60_000 });
}

export function useQueueCounts(enabled = true) {
  return useQuery({ queryKey: qk.queueCounts, queryFn: api.queueCounts, enabled, refetchInterval: 30_000 });
}
