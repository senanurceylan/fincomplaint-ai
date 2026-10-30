"""Etiket değişimi kontrolü: arşivdeki ürün/sorun etiketi, CFPB'nin güncel dökümündekiyle aynı mı?

CFPB şikâyetleri yayımladıktan sonra yeniden sınıflandırabiliyor. Alt kümedeki her şikâyeti
güncel complaints.csv.zip içinde Complaint ID ile bulup ürün ve sorun alanlarını karşılaştırıyoruz.

İndirme:  curl -o data/complaints_current.csv.zip https://files.consumerfinance.gov/ccdb/complaints.csv.zip
Çalıştır: python scripts/check_label_changes.py
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fincomplaint.data import COLUMNS, iter_archive_zip  # noqa: E402
from fincomplaint.prepare import PRODUCT_MAP  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("--subset", default="data/subset.parquet")
parser.add_argument("--current", default="data/complaints_current.csv.zip")
parser.add_argument("--report", default="reports/data_profile/label_changes.json")
args = parser.parse_args()

sub = pd.read_parquet(args.subset, columns=["complaint_id", "product", "sub_product", "issue", "sub_issue"])
ids = set(sub["complaint_id"])

found, total, columns = [], 0, None
for chunk in iter_archive_zip(args.current):  # aynı CSV biçimi
    total += len(chunk)
    columns = columns or list(chunk.columns)
    chunk = chunk.rename(columns=COLUMNS)
    found.append(chunk.loc[chunk["complaint_id"].isin(ids),
                           ["complaint_id", "product", "sub_product", "issue", "sub_issue"]])
cur = pd.concat(found)

m = sub.merge(cur, on="complaint_id", how="left", suffixes=("_archive", "_current"), indicator=True)
present = m[m["_merge"] == "both"]
res = {
    "current_dump_rows": total,
    "current_dump_has_narrative_column": "Consumer complaint narrative" in columns,
    "subset_rows": len(sub),
    "found_in_current": len(present),
    "missing_in_current": int((m["_merge"] == "left_only").sum()),
}
for col in ["product", "sub_product", "issue", "sub_issue"]:
    a, c = present[f"{col}_archive"].fillna(""), present[f"{col}_current"].fillna("")
    res[f"{col}_changed"] = int((a != c).sum())
lab_a = present["product_archive"].map(PRODUCT_MAP)
lab_c = present["product_current"].map(PRODUCT_MAP)
changed = present[lab_a != lab_c]
res["class_label_changed"] = len(changed)
res["class_label_change_pairs"] = (changed["product_archive"] + " -> " + changed["product_current"]
                                   ).value_counts().head(20).to_dict()
issue_changed = present[present["issue_archive"].fillna("") != present["issue_current"].fillna("")]
res["issue_change_pairs"] = (issue_changed["issue_archive"] + " -> " + issue_changed["issue_current"]
                             ).value_counts().head(20).to_dict()

Path(args.report).parent.mkdir(parents=True, exist_ok=True)
Path(args.report).write_text(json.dumps(res, indent=2, ensure_ascii=False))
print(json.dumps(res, indent=2, ensure_ascii=False))
