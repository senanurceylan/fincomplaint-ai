export const MAX_CHARS = 50_000; // schemas.NarrativeIn.max_length
export const MIN_CHARS = 20; // engine.MIN_CLEAN_CHARS (backend temizlikten sonra yeniden denetler)
export const MAX_REF = 64; // schemas.ComplaintIn.external_ref

export function validateNarrative(text: string): string | null {
  const t = text.trim();
  if (!t) return "Şikâyet metni boş olamaz.";
  if (t.length < MIN_CHARS) return `Metin en az ${MIN_CHARS} karakter olmalı.`;
  if (text.length > MAX_CHARS) return `Metin en fazla ${MAX_CHARS.toLocaleString("tr-TR")} karakter olabilir.`;
  return null;
}
