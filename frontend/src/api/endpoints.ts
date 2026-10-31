import { apiRequest } from "./client";
import type {
  AnalysisOut,
  ComplaintIn,
  ComplaintOut,
  ComplaintSummary,
  HistoryOut,
  IssueDecisionIn,
  IssueSuggestion,
  Me,
  ModelInfo,
  ProductDecisionIn,
  QueueCounts,
} from "./types";

const enc = encodeURIComponent;

export const api = {
  me: (token?: string) => apiRequest<Me>("/me", { token }),
  modelInfo: () => apiRequest<ModelInfo>("/model/info"),
  analyze: (narrative: string) => apiRequest<AnalysisOut>("/analyze", { method: "POST", body: { narrative } }),
  submitComplaint: (body: ComplaintIn) => apiRequest<ComplaintOut>("/complaints", { method: "POST", body }),
  myComplaints: (limit = 50, offset = 0) =>
    apiRequest<ComplaintSummary[]>("/complaints/mine", { query: { limit, offset } }),
  complaint: (id: number) => apiRequest<ComplaintOut>(`/complaints/${id}`),
  history: (id: number) => apiRequest<HistoryOut>(`/complaints/${id}/history`),
  issuePreview: (id: number, product: string) =>
    apiRequest<IssueSuggestion[]>(`/complaints/${id}/issue-suggestions`, { query: { product } }),
  decideProduct: (id: number, body: ProductDecisionIn) =>
    apiRequest<ComplaintOut>(`/complaints/${id}/product`, { method: "POST", body }),
  decideIssue: (id: number, body: IssueDecisionIn) =>
    apiRequest<ComplaintOut>(`/complaints/${id}/issue`, { method: "POST", body }),
  productReviewQueue: (limit = 20, offset = 0) =>
    apiRequest<ComplaintSummary[]>("/review/product-queue", { query: { limit, offset } }),
  queueCounts: () => apiRequest<QueueCounts>("/queues"),
  productQueue: (product: string, includeCompleted: boolean, limit = 20, offset = 0) =>
    apiRequest<ComplaintSummary[]>(`/queues/${enc(product)}`, {
      query: { include_completed: includeCompleted, limit, offset },
    }),
};
