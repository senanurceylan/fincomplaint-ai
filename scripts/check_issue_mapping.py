"""Sorun adı eşlemelerinin (src/fincomplaint/issues.py) semantik varsayımlarını gerçek kayıtlarla kontrol eder.

Her eşleme (eski ad -> kanonik ad) için:
- iki adın hangi yıllarda kullanıldığı (ad değişikliği ise dönemler ardışık olmalı, üst üste binmemeli),
- alt sorun (sub_issue) dağılımlarının örtüşmesi: eski adın kayıtlarının yüzde kaçı, kanonik adda da görülen bir
  alt soruna sahip (aynı kavram ise yüksek olmalı),
- her ad için örnek Complaint ID'ler (CFPB'nin kamuya açık kimlikleri; metin GitHub'a gitmez).
Metinden kısa alıntılar yalnızca yerel dosyaya yazılır: reports/phase4/mapping_examples_local.md (.gitignore'da).

Çalıştır: python scripts/check_issue_mapping.py
Çıktı:    reports/phase4/issue_mapping_check.json, reports/phase4/issue_mapping_check.csv
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fincomplaint.issues import ISSUE_MAP, ISSUE_MAP_BY_PRODUCT  # noqa: E402
from fincomplaint.prepare import map_labels  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("--pool", default="data/narratives_all.parquet")
parser.add_argument("--out", default="reports/phase4")
args = parser.parse_args()
out = Path(args.out)
out.mkdir(parents=True, exist_ok=True)

cols = ["date_received", "product", "sub_product", "issue", "sub_issue", "complaint_id"]
df = pq.read_table(args.pool, columns=cols).to_pandas()
df = df[df["date_received"].dt.year.between(2017, 2025)]
df["label"] = map_labels(df["product"], df["sub_product"], "v2")
df = df[df["label"].notna()]
df["year"] = df["date_received"].dt.year

checks = [{"kind": "all_products", "label": None, "old": o, "new": n} for o, n in ISSUE_MAP.items()]
checks += [{"kind": "product_specific", "label": lab, "old": o, "new": n} for (lab, o), n in ISSUE_MAP_BY_PRODUCT.items()]

rows, examples = [], []
for c in checks:
    base = df if c["label"] is None else df[df["label"] == c["label"]]
    old, new = base[base["issue"] == c["old"]], base[base["issue"] == c["new"]]
    r = {**c, "n_old": len(old), "n_new": len(new),
         "old_years": f"{old['year'].min()}-{old['year'].max()}" if len(old) else "",
         "new_years": f"{new['year'].min()}-{new['year'].max()}" if len(new) else "",
         "old_first": str(old["date_received"].min().date()) if len(old) else "",
         "old_last": str(old["date_received"].max().date()) if len(old) else "",
         "new_first": str(new["date_received"].min().date()) if len(new) else "",
         "new_last": str(new["date_received"].max().date()) if len(new) else "",
         # ardışık: eski ad, yeni ad ilk görülmeden en geç 7 gün sonra bırakılmış (ad değişikliği);
         # eşzamanlı: iki ad aynı dönemde birlikte kullanılıyor (aynı kavramın farklı alt ürün formlarındaki adı)
         "relation": ("ardışık" if len(old) and len(new) and
                      old["date_received"].max() <= new["date_received"].min() + pd.Timedelta(days=7)
                      else "eşzamanlı"),
         "sub_products_old": "; ".join(old["sub_product"].fillna("(yok)").value_counts().head(3).index),
         "sub_products_new": "; ".join(new["sub_product"].fillna("(yok)").value_counts().head(3).index),
         "products_old": "; ".join(old["label"].value_counts().head(3).index),
         "products_new": "; ".join(new["label"].value_counts().head(3).index)}
    if c["kind"] == "product_specific":
        # 2023'te ayrılan yeni sorun: alt sorunları 2023 öncesinde kanonik ad altında görülüyor mu?
        new_pre = new[new["year"] < 2023]
        sub_old = set(old["sub_issue"].dropna())
        r["share_old_sub_issues_seen_under_new_before_2023"] = (
            float(old["sub_issue"].isin(set(new_pre["sub_issue"].dropna())).mean()) if len(old) else None)
        r["old_sub_issues_top"] = "; ".join(old["sub_issue"].value_counts().head(4).index)
        r["new_pre2023_sub_issues_matching"] = "; ".join(sorted(sub_old & set(new_pre["sub_issue"].dropna())))
    else:
        r["share_old_with_sub_issue_also_under_new"] = (
            float(old["sub_issue"].isin(set(new["sub_issue"].dropna())).mean()) if len(old) else None)
        r["old_sub_issues_top"] = "; ".join(old["sub_issue"].dropna().value_counts().head(3).index)
        r["new_sub_issues_top"] = "; ".join(new["sub_issue"].dropna().value_counts().head(3).index)
    r["example_ids_old"] = ", ".join(old.sample(min(3, len(old)), random_state=42)["complaint_id"]) if len(old) else ""
    r["example_ids_new"] = ", ".join(new.sample(min(3, len(new)), random_state=42)["complaint_id"]) if len(new) else ""
    rows.append(r)
    for side, part in (("eski", old), ("yeni", new)):
        examples += [(c["old"], c["new"], side, i) for i in part.sample(min(2, len(part)), random_state=42)["complaint_id"]]

res = pd.DataFrame(rows)
res.to_csv(out / "issue_mapping_check.csv", index=False)
(out / "issue_mapping_check.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False, default=str))

# Yerel (GitHub'a gitmeyen) metin alıntıları
ids = {e[3] for e in examples}
txt = pq.read_table(args.pool, columns=["complaint_id", "narrative", "sub_issue"],
                    filters=[("complaint_id", "in", ids)]).to_pandas().set_index("complaint_id")
lines = ["# Sorun eşlemesi örnekleri (YEREL, GitHub'a gitmez)", ""]
for o, n, side, i in examples:
    t = " ".join(str(txt.loc[i, "narrative"]).split())[:220]
    lines += [f"- **{o} → {n}** ({side} ad) · {i} · alt sorun: {txt.loc[i, 'sub_issue']}", f"  > {t}…", ""]
(out / "mapping_examples_local.md").write_text("\n".join(lines))
pd.set_option("display.width", 250, "display.max_colwidth", 60)
print(res[["kind", "label", "old", "n_old", "n_new", "old_first", "old_last", "new_first", "relation",
           "sub_products_old", "sub_products_new"] +
          [c for c in res.columns if c.startswith("share")]].to_string())
