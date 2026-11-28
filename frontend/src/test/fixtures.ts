// Testler için YAPAY veriler. Gerçek şikâyet ya da ölçüm değildir.
import type { AnalysisOut, ComplaintOut, ComplaintSummary, HistoryOut, Me, ModelInfo, QueueCounts } from "../api/types";

export const BASE = "http://localhost/api";
export const TOKENS = { intake: "tok-intake-123", expert: "tok-expert-456", admin: "tok-admin-789" };
export const USERS: Record<string, Me> = {
  [TOKENS.intake]: { id: 1, username: "giris", role: "intake" },
  [TOKENS.expert]: { id: 2, username: "uzman", role: "expert" },
  [TOKENS.admin]: { id: 3, username: "yonetici", role: "admin" },
};

export const modelInfo: ModelInfo = {
  model_version: "fc-test-0001",
  product_threshold: 0.83,
  products: ["Kredi kartı", "Kredi raporu"],
  issue_classes: {
    "Kredi kartı": ["ücret itirazı", "kart çalındı", "faiz oranı", "diğer kart sorunu"],
    "Kredi raporu": ["hatalı bilgi", "izinsiz sorgu", "soruşturma sorunu"],
  },
  product_policy: "isotonic, Aşama 2-3 baseline; eşik yalnızca 2021 doğrulamasında seçildi",
  scope: "Eşik ve %5 hedefi yalnızca ürün hatası içindir; sorun otomatik atanmaz.",
};

export const analysis: AnalysisOut = {
  product: "Kredi kartı",
  product_confidence: 0.95,
  product_alternatives: [
    { product: "Kredi kartı", confidence: 0.95 },
    { product: "Kredi raporu", confidence: 0.05 },
  ],
  threshold: 0.83,
  decision: "AUTO_ASSIGN_PRODUCT_QUEUE",
  issue_suggestions_for: "Kredi kartı",
  issue_suggestions: [
    { rank: 1, issue: "kart çalındı", score: 0.6123 },
    { rank: 2, issue: "ücret itirazı", score: 0.2 },
    { rank: 3, issue: "faiz oranı", score: 0.1 },
  ],
  model_version: "fc-test-0001",
  note: "Ürün otomasyonu yalnızca ürün kuyruğuna atamadır. Sorunu her zaman uzman seçer.",
};

const t = "2026-10-31T12:00:00Z";
export function summary(over: Partial<ComplaintSummary> = {}): ComplaintSummary {
  return {
    id: 7,
    external_ref: "T-7",
    status: "NEEDS_PRODUCT_REVIEW",
    queue_product: null,
    product_source: null,
    final_issue: null,
    created_at: t,
    updated_at: t,
    ...over,
  };
}

export function complaint(over: Partial<ComplaintOut> = {}): ComplaintOut {
  return {
    ...summary(),
    narrative: "Yapay test metni: kart ve rapor sorunu",
    model_product: "Kredi kartı",
    model_product_confidence: 0.5,
    model_decision: "PRODUCT_REVIEW",
    current_issue_suggestions_for: "Kredi kartı",
    current_issue_suggestions: analysis.issue_suggestions,
    completed_by: null,
    completed_at: null,
    ...over,
  };
}

export const counts: QueueCounts = { product_review: 2, issue_review_by_product: { "Kredi kartı": 5 }, completed: 11 };

export function history(id = 7): HistoryOut {
  return {
    complaint_id: id,
    predictions: [
      {
        id: 1,
        trigger: "SUBMISSION",
        model_version: "fc-test-0001",
        product: "Kredi kartı",
        product_confidence: 0.5,
        product_alternatives: [],
        threshold: 0.83,
        decision: "PRODUCT_REVIEW",
        issue_suggestions_for: "Kredi kartı",
        issue_suggestions: analysis.issue_suggestions,
        created_at: t,
      },
    ],
    reviews: [],
    events: [
      { id: 1, actor_id: 1, event_type: "SUBMITTED", data: {}, created_at: t },
      {
        id: 2,
        actor_id: null,
        event_type: "MODEL_PREDICTION",
        data: { product: "Kredi kartı", confidence: 0.5, threshold: 0.83, decision: "PRODUCT_REVIEW" },
        created_at: t,
      },
    ],
    actors: { "1": "giris" },
  };
}
