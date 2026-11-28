// src/fincomplaint/api/schemas.py ile birebir. Alan eklemeden önce backend şemasını kontrol edin.

export type Role = "intake" | "expert" | "admin";
export type ProductDecision = "AUTO_ASSIGN_PRODUCT_QUEUE" | "PRODUCT_REVIEW";
export type ComplaintStatus = "NEEDS_PRODUCT_REVIEW" | "NEEDS_ISSUE_REVIEW" | "COMPLETED";
export type ProductSource = "MODEL_AUTO" | "EXPERT";

export interface Me {
  id: number;
  username: string;
  role: Role;
}

export interface ModelInfo {
  model_version: string;
  product_threshold: number;
  products: string[];
  issue_classes: Record<string, string[]>;
  product_policy: string;
  scope: string;
}

/** Sorun önerisi. `score` yalnızca sıralama içindir, kalibre edilmiş olasılık DEĞİLDİR. */
export interface IssueSuggestion {
  rank: number;
  issue: string;
  score: number;
}

export interface ProductAlt {
  product: string;
  /** Isotonic kalibre ürün güveni */
  confidence: number;
}

export interface AnalysisOut {
  product: string;
  product_confidence: number;
  product_alternatives: ProductAlt[];
  threshold: number;
  decision: ProductDecision;
  issue_suggestions_for: string;
  issue_suggestions: IssueSuggestion[];
  model_version: string;
  note: string;
}

export interface ComplaintIn {
  narrative: string;
  external_ref?: string | null;
}

export interface ComplaintSummary {
  id: number;
  external_ref: string | null;
  status: ComplaintStatus;
  queue_product: string | null;
  product_source: ProductSource | null;
  final_issue: string | null;
  created_at: string;
  updated_at: string;
}

export interface ComplaintOut extends ComplaintSummary {
  /** intake rolü için her zaman null */
  narrative: string | null;
  model_product: string | null;
  model_product_confidence: number | null;
  model_decision: ProductDecision | null;
  current_issue_suggestions_for: string | null;
  current_issue_suggestions: IssueSuggestion[];
  completed_by: number | null;
  completed_at: string | null;
}

export interface PredictionOut {
  id: number;
  trigger: "SUBMISSION" | "PRODUCT_CHANGE";
  model_version: string;
  product: string | null;
  product_confidence: number | null;
  product_alternatives: ProductAlt[] | null;
  threshold: number | null;
  decision: ProductDecision | null;
  issue_suggestions_for: string;
  issue_suggestions: IssueSuggestion[];
  created_at: string;
}

export interface ReviewOut {
  id: number;
  reviewer_id: number;
  stage: "PRODUCT" | "ISSUE";
  action: "CONFIRM" | "CORRECT" | "SELECT";
  model_value: string | null;
  previous_value: string | null;
  new_value: string;
  suggestion_rank: number | null;
  note: string | null;
  created_at: string;
}

export interface EventOut {
  id: number;
  actor_id: number | null;
  event_type: string;
  data: Record<string, unknown>;
  created_at: string;
}

export interface HistoryOut {
  complaint_id: number;
  predictions: PredictionOut[];
  reviews: ReviewOut[];
  events: EventOut[];
  /** JSON anahtarları string gelir: kullanıcı kimliği -> kullanıcı adı */
  actors: Record<string, string>;
}

export interface QueueCounts {
  product_review: number;
  issue_review_by_product: Record<string, number>;
  completed: number;
}

export interface ProductDecisionIn {
  product: string;
  note?: string | null;
}

export interface IssueDecisionIn {
  issue: string;
  note?: string | null;
}
