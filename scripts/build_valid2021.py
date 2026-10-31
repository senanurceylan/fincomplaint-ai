"""Genişletilmiş doğrulama verisi (val2021_full): 2021 yılındaki tüm metinli, tekrarsız şikâyetler.

Bu veri YALNIZCA kalibrasyon ve eşik/yöntem seçimi için kullanılır; model eğitimi 2017-2020 alt kümesinde
(data/subset_v2.parquet) kalır, test 2022-2025 alt kümesi değişmez.

Temizleme kuralları (alt kümeyle aynı):
1. Kaynak: CFPB FOIA metin arşivi (data/narratives_all.parquet, 21 zip'ten üretildi).
2. 2017-2025 havuzu; etiket v2 (PRODUCT_MAP + SUB_PRODUCT_OVERRIDES_V2), eşlenemeyen/dışlanan ürünler çıkar.
3. Temiz metin (clean_text) 20 karakterden kısa olanlar çıkar.
4. Aynı temiz metin 2017-2025 havuzunda birden fazla kez geçiyorsa yalnızca en erken kayıt tutulur.
   Böylece 2021 kaydının metni 2017-2020'de görülmüşse o 2021 kaydı düşer.
5. 2021 kayıtlarından, eğitim veya test alt kümesiyle şu ölçütlerden birinde çakışan kayıt çıkarılır:
   Complaint ID, ham metnin SHA256'sı, temiz metnin SHA256'sı, yalnız harf/rakam bırakılmış metnin SHA256'sı.

Çalıştır: python scripts/build_valid2021.py
Çıktı:    data/val2021_full.parquet (GitHub'a gitmez), reports/phase4/valid2021_manifest.json
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fincomplaint.issues import harmonize_issue  # noqa: E402
from fincomplaint.prepare import clean_text, map_labels  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("--pool", default="data/narratives_all.parquet")
parser.add_argument("--subset", default="data/subset_v2.parquet")
parser.add_argument("--year", type=int, default=2021)
parser.add_argument("--out", default="data/val2021_full.parquet")
parser.add_argument("--manifest", default="reports/phase4/valid2021_manifest.json")
args = parser.parse_args()

_ALNUM = re.compile(r"[^a-z0-9]+")


def h(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def alnum(s: str) -> str:
    return _ALNUM.sub("", s.lower())


def file_sha(path) -> str:
    d = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            d.update(chunk)
    return d.hexdigest()


META = ["date_received", "product", "sub_product", "issue", "sub_issue", "company", "complaint_id"]
man = {"source": {"pool": args.pool, "pool_sha256": file_sha(args.pool),
                  "archive": "CFPB Consumer Complaint Database Narratives Archive (FOIA), 21 CCDB_Export zip"}}

# 1-4: tüm 2017-2025 havuzunda temiz metin özeti; metinler yalnızca hedef yıl için bellekte tutulur.
parts, keep_text = [], []
for batch in pq.ParquetFile(args.pool).iter_batches(batch_size=200_000, columns=META + ["narrative"]):
    b = batch.to_pandas()
    b = b[b["date_received"].dt.year.between(2017, 2025)]
    if b.empty:
        continue
    clean = b["narrative"].map(clean_text)
    b["text_len"] = clean.str.len()
    b["clean_sha"] = clean.map(h)
    is_y = b["date_received"].dt.year == args.year
    keep_text.append(b.loc[is_y, ["complaint_id", "narrative"]].assign(text=clean[is_y]))
    parts.append(b.drop(columns="narrative"))
df = pd.concat(parts, ignore_index=True)
texts = pd.concat(keep_text, ignore_index=True)
del parts, keep_text

man["pool_2017_2025"] = len(df)
man["pool_year_raw"] = int((df["date_received"].dt.year == args.year).sum())
df["label"] = map_labels(df["product"], df["sub_product"], "v2")
df = df[df["label"].notna()]
man["after_label_v2"] = len(df)
df = df[df["text_len"] >= 20]
man["after_short_text"] = len(df)
df = df.sort_values(["date_received", "complaint_id"])
is_year = df["date_received"].dt.year == args.year
first_seen = ~df.duplicated("clean_sha", keep="first")
man["year_records_before_dedup"] = int(is_year.sum())
man["year_removed_dup_of_earlier_year"] = int((is_year & ~first_seen &
                                              df["clean_sha"].isin(df.loc[~is_year &
                                                                          (df["date_received"].dt.year < args.year),
                                                                          "clean_sha"])).sum())
man["year_removed_dup_total"] = int((is_year & ~first_seen).sum())
val = df[is_year & first_seen].drop(columns=["text_len"]).merge(texts, on="complaint_id", how="left")
del df, texts
assert val["text"].notna().all()
man["year_after_dedup"] = len(val)

# 5: eğitim ve test alt kümeleriyle çakışma kontrolü (dört ölçüt)
sub = pd.read_parquet(args.subset)
sub["clean"] = sub["narrative"].map(clean_text)
d = sub["date_received"]
tr, te = sub[d <= "2020-12-31"], sub[d > "2021-12-31"]
old_val = sub[(d > "2020-12-31") & (d <= "2021-12-31")]
val["raw_sha"] = val["narrative"].map(h)
val["alnum_sha"] = val["text"].map(lambda s: h(alnum(s)))
overlap = {}
drop = pd.Series(False, index=val.index)
for name, part in [("train_2017_2020", tr), ("test_2022_2025", te)]:
    keys = {"complaint_id": set(part["complaint_id"]),
            "raw_sha": set(part["narrative"].map(h)),
            "clean_sha": set(part["clean"].map(h)),
            "alnum_sha": set(part["clean"].map(lambda s: h(alnum(s))))}
    o = {}
    for k, s in keys.items():
        hit = val[k].isin(s)
        o[k] = int(hit.sum())
        drop |= hit
    overlap[name] = o
man["overlap_before_removal"] = overlap
val = val[~drop].reset_index(drop=True)
man["removed_overlap"] = int(drop.sum())
man["rows"] = len(val)
man["contains_old_subset_valid_rows"] = int(val["complaint_id"].isin(set(old_val["complaint_id"])).sum())
man["old_subset_valid_rows"] = len(old_val)

# Kontrol: kalan kayıtlarda sıfır çakışma
for name, part in [("train_2017_2020", tr), ("test_2022_2025", te)]:
    assert not val["clean_sha"].isin(set(part["clean"].map(h))).any(), name
    assert not val["complaint_id"].isin(set(part["complaint_id"])).any(), name
assert val["clean_sha"].is_unique and val["complaint_id"].is_unique

# Alan varlığı ve dağılımlar
man["missing_ratio"] = val[["date_received", "product", "sub_product", "issue", "sub_issue", "narrative"]] \
    .isna().mean().round(4).to_dict()
val["issue_h"] = harmonize_issue(val["label"], val["issue"])
man["label_counts"] = val["label"].value_counts().to_dict()
man["label_share"] = val["label"].value_counts(normalize=True).round(4).to_dict()
man["old_subset_valid_label_share"] = old_val["label"].value_counts(normalize=True).round(4).to_dict()
man["train_label_share"] = tr["label"].value_counts(normalize=True).round(4).to_dict()
man["by_month"] = val["date_received"].dt.month.value_counts().sort_index().to_dict()
man["n_issue_raw"] = int(val["issue"].nunique())
man["n_issue_harmonized"] = int(val["issue_h"].nunique())
man["narrative_words"] = val["narrative"].str.split().str.len().describe().round(1).to_dict()

out = Path(args.out)
out.parent.mkdir(parents=True, exist_ok=True)
val.drop(columns=["raw_sha", "alnum_sha"]).to_parquet(out, index=False)
man["output"] = {"path": str(out), "sha256": file_sha(out)}
man["subset_sha256"] = file_sha(args.subset)
Path(args.manifest).parent.mkdir(parents=True, exist_ok=True)
Path(args.manifest).write_text(json.dumps(man, indent=2, ensure_ascii=False, default=str))
print(json.dumps(man, indent=1, ensure_ascii=False, default=str))
