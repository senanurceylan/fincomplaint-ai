"""Veri sürümü v2: v1 alt kümesinin AYNI satırlarını v2 etiket kurallarıyla yeniden etiketler.

Satırlar değişmez (aynı örneklem), yalnızca etiketler düzelir ve dışlanan alt ürünler çıkarılır; böylece
v1 ile v2 arasındaki fark yalnızca etiket düzeltmesinden gelir. v1 dosyası ve sonuçları olduğu gibi kalır.

Çalıştır: python scripts/relabel_subset.py
Çıktı:    data/subset_v2.parquet (GitHub'a gitmez), reports/v2/data_manifest.json
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fincomplaint.prepare import SUB_PRODUCT_OVERRIDES_V2, map_labels  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("--src", default="data/subset.parquet")
parser.add_argument("--pool", default="data/narratives_all.parquet")
parser.add_argument("--out", default="data/subset_v2.parquet")
parser.add_argument("--manifest", default="reports/v2/data_manifest.json")
parser.add_argument("--train-end", default="2020-12-31")
parser.add_argument("--valid-end", default="2021-12-31")
args = parser.parse_args()


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def split_of(d):
    return pd.Series(pd.cut(d, [pd.Timestamp.min, pd.Timestamp(args.train_end) + pd.Timedelta(days=1),
                                pd.Timestamp(args.valid_end) + pd.Timedelta(days=1), pd.Timestamp.max],
                            labels=["train", "valid", "test"], right=False), index=d.index).astype(str)


v1 = pd.read_parquet(args.src)
v1_label = map_labels(v1["product"], v1["sub_product"], "v1")
v2_label = map_labels(v1["product"], v1["sub_product"], "v2")
assert (v1_label == v1["label"]).all(), "v1 dosyasındaki etiketler v1 kurallarıyla uyuşmuyor"

changed = v1_label.ne(v2_label) & ~(v1_label.isna() & v2_label.isna())
split = split_of(v1["date_received"])
detail = (v1[changed].assign(v1=v1_label[changed], v2=v2_label[changed].fillna("(dışlandı)"), split=split[changed])
          .groupby(["product", "sub_product", "v1", "v2", "split"]).size().rename("n").reset_index())

v2 = v1.assign(label=v2_label)[v2_label.notna()].reset_index(drop=True)
Path(args.out).parent.mkdir(parents=True, exist_ok=True)
v2.to_parquet(args.out, index=False)

# Aynı kuralların tüm 2017-2025 metinli havuzda kaç kaydı etkilediği (alt küme dışı dahil)
pool = pq.read_table(args.pool, columns=["date_received", "product", "sub_product"]).to_pandas()
pool = pool[pool["date_received"].dt.year.between(2017, 2025)]
pool_hits = {f"{p} / {s}": {"n": int(((pool["product"] == p) & (pool["sub_product"] == s)).sum()),
                            "years": sorted(pool.loc[(pool["product"] == p) & (pool["sub_product"] == s),
                                                     "date_received"].dt.year.unique().tolist()),
                            "v2_label": t or "(dışlandı)"}
             for (p, s), t in SUB_PRODUCT_OVERRIDES_V2.items()}

manifest = {
    "data_version": "v2",
    "label_version": "v2",
    "source": {"file": args.src, "sha256": sha256(args.src), "rows": len(v1), "label_version": "v1"},
    "output": {"file": args.out, "sha256": sha256(args.out), "rows": len(v2)},
    "changed_rows": int(changed.sum()),
    "relabelled_rows": int((changed & v2_label.notna()).sum()),
    "excluded_rows": int(v2_label.isna().sum()),
    "changes": detail.to_dict("records"),
    "rules_pool_2017_2025": pool_hits,
    "split_rows_v2": v2.assign(split=split_of(v2["date_received"]))["split"].value_counts().to_dict(),
    "label_counts_v1": v1["label"].value_counts().to_dict(),
    "label_counts_v2": v2["label"].value_counts().to_dict(),
}
Path(args.manifest).parent.mkdir(parents=True, exist_ok=True)
Path(args.manifest).write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
print(json.dumps(manifest, indent=2, ensure_ascii=False))
