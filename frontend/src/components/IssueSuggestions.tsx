import type { IssueSuggestion } from "../api/types";
import { fmtDec2 } from "../lib/format";

export const ISSUE_SCORE_NOTE =
  "Sıralama skoru yalnızca önerileri sıralamak içindir; kalibre edilmiş bir olasılık ya da güven değildir. " +
  "Ürün eşiği (0,83) ve %5 hedefi sorunlar için geçerli değildir. Sorunu her zaman uzman seçer.";

/** Top-3 sorun önerisi, salt okunur. Skor yüzde ya da güven çubuğu olarak gösterilmez. */
export function IssueSuggestionList({
  suggestions,
  forProduct,
  caption,
}: {
  suggestions: IssueSuggestion[];
  forProduct: string;
  caption?: string;
}) {
  return (
    <div>
      <p className="mb-2 text-xs text-slate-500">
        {caption ?? "Önerilen sorunlar"} · <span className="font-medium text-slate-700">{forProduct}</span> sorun modelinden
      </p>
      <ol className="space-y-1.5" aria-label="Sorun önerileri">
        {suggestions.map((s) => (
          <li key={s.rank} className="flex items-center gap-3 rounded-lg border border-slate-200 px-3 py-2">
            <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-navy-50 text-xs font-semibold text-navy-800">
              {s.rank}
            </span>
            <span className="min-w-0 flex-1 text-sm text-slate-800">{s.issue}</span>
            <span className="shrink-0 text-[11px] text-slate-400" title={ISSUE_SCORE_NOTE}>
              sıralama skoru {fmtDec2(s.score)}
            </span>
          </li>
        ))}
      </ol>
      <p className="mt-2 text-[11px] leading-relaxed text-slate-500">{ISSUE_SCORE_NOTE}</p>
    </div>
  );
}
