"""Tüm metinli kayıtlardan yönetilebilir bir alt küme hazırlar ve veri kalitesini raporlar.

Adımlar:
1. 2017-2025 arası, 9 ürün sınıfına eşlenen kayıtlar (2017 öncesi eski ürün listesi, 2026 eksik yıl).
2. Temizlenmiş metne göre tekrar analizi; aynı metnin yalnızca en erken kaydı tutulur.
3. Her yıldan eşit sayıda rastgele kayıt (yıl içi doğal sınıf dağılımı korunur).

Çalıştır: python scripts/make_subset.py
Çıktı:    data/subset.parquet, reports/data_profile/subset_profile.json, reports/data_profile/examples.md
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fincomplaint.prepare import clean_text, map_labels  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("--data", default="data/narratives_all.parquet")
parser.add_argument("--years", default="2017-2025")
parser.add_argument("--per-year", type=int, default=11_000)
parser.add_argument("--out", default="data/subset.parquet")
parser.add_argument("--report", default="reports/data_profile")
parser.add_argument("--seed", type=int, default=42)
# Alt küme v1 etiketleriyle seçildi; v2 için aynı satırlar scripts/relabel_subset.py ile yeniden etiketlenir.
parser.add_argument("--label-version", default="v1", choices=["v1", "v2"])
args = parser.parse_args()

first, last = map(int, args.years.split("-"))
META = ["date_received", "product", "sub_product", "issue", "sub_issue", "company", "complaint_id"]

# Tüm metinleri belleğe almamak için parça parça okuyup temiz metnin özetini (hash) ve uzunluğunu tutuyoruz.
parts = []
for batch in pq.ParquetFile(args.data).iter_batches(batch_size=200_000, columns=META + ["narrative"]):
    b = batch.to_pandas()
    text = b.pop("narrative").map(clean_text)
    b["text_len"] = text.str.len()
    b["text_hash"] = pd.util.hash_pandas_object(text, index=False).to_numpy()
    parts.append(b)
df = pd.concat(parts, ignore_index=True)
del parts
df["year"] = df["date_received"].dt.year
prof = {"all_narratives": len(df)}

df = df[df["year"].between(first, last)]
prof["in_years"] = len(df)

df["label"] = map_labels(df["product"], df["sub_product"], args.label_version)
prof["dropped_unmapped_products"] = df.loc[df["label"].isna(), "product"].value_counts().to_dict()
df = df[df["label"].notna()].copy()

short = df["text_len"] < 20
prof["dropped_short_text"] = int(short.sum())
df = df[~short]

# Tekrar analizi: aynı temiz metin birden fazla şikâyette geçiyor mu, farklı etiketlerle mi?
df = df.sort_values(["date_received", "complaint_id"])
dup = df.duplicated("text_hash", keep=False)
groups = df[dup].groupby("text_hash")
prof["duplicates"] = {
    "records_in_duplicate_groups": int(dup.sum()),
    "duplicate_groups": int(groups.ngroups),
    "removed_keep_earliest": int(df.duplicated("text_hash").sum()),
    "groups_with_conflicting_label": int((groups["label"].nunique() > 1).sum()),
    "groups_spanning_multiple_years": int((groups["year"].nunique() > 1).sum()),
    "duplicate_ratio": round(float(df.duplicated("text_hash").mean()), 4),
}
df = df.drop_duplicates("text_hash", keep="first")
prof["after_dedup"] = len(df)
prof["population_by_year"] = df["year"].value_counts().sort_index().to_dict()
prof["population_label_by_year"] = pd.crosstab(df["label"], df["year"]).to_dict()

sample = pd.concat([g.sample(min(len(g), args.per_year), random_state=args.seed)
                    for _, g in df.groupby("year")])
ids = set(sample["complaint_id"])
narr = pq.read_table(args.data, columns=["complaint_id", "narrative"],
                     filters=[("complaint_id", "in", ids)]).to_pandas()
sample = (sample.merge(narr, on="complaint_id", how="left")
                .drop(columns=["text_hash", "text_len"])
                .sort_values("date_received").reset_index(drop=True))
Path(args.out).parent.mkdir(parents=True, exist_ok=True)
sample.to_parquet(args.out, index=False)

prof["subset"] = {
    "rows": len(sample),
    "date_min": str(sample["date_received"].min().date()),
    "date_max": str(sample["date_received"].max().date()),
    "by_year": sample["year"].value_counts().sort_index().to_dict(),
    "label_counts": sample["label"].value_counts().to_dict(),
    "label_share": sample["label"].value_counts(normalize=True).round(4).to_dict(),
    "n_issue": int(sample["issue"].nunique()),
    "missing_ratio": sample.isna().mean().round(4).to_dict(),
    "narrative_words": sample["narrative"].str.split().str.len().describe().round(1).to_dict(),
}

rep = Path(args.report)
rep.mkdir(parents=True, exist_ok=True)
(rep / "subset_profile.json").write_text(json.dumps(prof, indent=2, ensure_ascii=False, default=str))

# 15 gerçek örnek: her sınıftan en az bir tane, metin ilk 300 karakter
ex = pd.concat([g.sample(1, random_state=args.seed) for _, g in sample.groupby("label")])
ex = pd.concat([ex, sample.drop(ex.index).sample(15 - len(ex), random_state=args.seed)])
lines = ["# CFPB alt kümesinden 15 gerçek kayıt", "",
         "Kaynak: CFPB FOIA metin arşivi. Metinler kısaltılmıştır (ilk 300 karakter). XXXX = CFPB'nin maskelediği kişisel bilgi.", ""]
for _, r in ex.iterrows():
    text = " ".join(r["narrative"].split())[:300]
    lines += [f"## {r['complaint_id']} · {r['date_received'].date()} · {r['label']}",
              f"- **Ürün:** {r['product']}" + (f" / {r['sub_product']}" if pd.notna(r['sub_product']) else ""),
              f"- **Sorun:** {r['issue']}" + (f" / {r['sub_issue']}" if pd.notna(r['sub_issue']) else ""),
              f"- **Şirket:** {r['company']}", f"- **Metin:** {text}…", ""]
(rep / "examples.md").write_text("\n".join(lines))
print(json.dumps({k: v for k, v in prof.items() if not k.startswith("population_label")},
                 indent=2, ensure_ascii=False, default=str))
