const pct1 = new Intl.NumberFormat("tr-TR", { style: "percent", minimumFractionDigits: 1, maximumFractionDigits: 1 });
const num = new Intl.NumberFormat("tr-TR");
const dec2 = new Intl.NumberFormat("tr-TR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const dec3 = new Intl.NumberFormat("tr-TR", { minimumFractionDigits: 3, maximumFractionDigits: 3 });
const dt = new Intl.DateTimeFormat("tr-TR", { dateStyle: "medium", timeStyle: "short" });

/** 0,392 -> "%39,2" */
export const fmtPct = (x: number | null | undefined) => (x == null ? "—" : pct1.format(x));
export const fmtNum = (x: number | null | undefined) => (x == null ? "—" : num.format(x));
/** 0,83 -> "0,83" */
export const fmtDec2 = (x: number | null | undefined) => (x == null ? "—" : dec2.format(x));
export const fmtDec3 = (x: number | null | undefined) => (x == null ? "—" : dec3.format(x));
export const fmtDate = (iso: string | null | undefined) => (iso ? dt.format(new Date(iso)) : "—");

export const STATUS_LABELS = {
  NEEDS_PRODUCT_REVIEW: "Ürün incelemesi bekliyor",
  NEEDS_ISSUE_REVIEW: "Sorun seçimi bekliyor",
  COMPLETED: "Tamamlandı",
} as const;

export const DECISION_LABELS = {
  AUTO_ASSIGN_PRODUCT_QUEUE: "Ürün kuyruğuna otomatik atandı",
  PRODUCT_REVIEW: "Ürün uzman incelemesine",
} as const;

export const SOURCE_LABELS = { MODEL_AUTO: "Model (otomatik)", EXPERT: "Uzman" } as const;

export const EVENT_LABELS: Record<string, string> = {
  SUBMITTED: "Şikâyet gönderildi",
  MODEL_PREDICTION: "Model ürün tahmini yaptı",
  AUTO_ASSIGNED_TO_PRODUCT_QUEUE: "Ürün kuyruğuna otomatik atandı",
  SENT_TO_PRODUCT_REVIEW: "Ürün uzman incelemesine gönderildi",
  ISSUE_SUGGESTIONS_RECOMPUTED: "Sorun önerileri yeni ürüne göre yeniden hesaplandı",
  PRODUCT_CONFIRMED: "Uzman ürünü onayladı",
  PRODUCT_CORRECTED: "Uzman ürünü düzeltti",
  ISSUE_SELECTED: "Uzman nihai sorunu seçti",
  COMPLETED: "Şikâyet tamamlandı",
};
