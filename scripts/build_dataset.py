"""CFPB FOIA metin arşivinden (21 zip) metinli tüm kayıtları tek parquet'e toplar ve ham profil çıkarır.

İndirme:  python scripts/fetch_archive.py         (zip'ler data/raw/ altına)
Çalıştır: python scripts/build_dataset.py
Çıktı:    data/narratives_all.parquet  (GitHub'a gitmez)
          reports/data_profile/raw_profile.json
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fincomplaint.data import COLUMNS, iter_archive_zip  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("--raw", default="data/raw")
parser.add_argument("--out", default="data/narratives_all.parquet")
parser.add_argument("--report", default="reports/data_profile")
args = parser.parse_args()

zips = sorted(Path(args.raw).glob("CCDB_Export_*.zip"), key=lambda p: int(p.name.split("_")[2]))
if not zips:
    sys.exit(f"{args.raw} içinde CCDB_Export_*.zip yok")

per_file, missing_by_col, frames = [], None, []
for z in zips:
    rows = with_text = 0
    dates = []
    for chunk in iter_archive_zip(z):
        rows += len(chunk)
        miss = chunk.isna().sum()
        missing_by_col = miss if missing_by_col is None else missing_by_col.add(miss, fill_value=0)
        text = chunk["Consumer complaint narrative"].fillna("").str.strip() != ""
        with_text += int(text.sum())
        chunk = chunk[text].rename(columns=COLUMNS)
        chunk["source_file"] = z.name
        dates.append(pd.to_datetime(chunk["date_received"], errors="coerce"))
        frames.append(chunk)
    d = pd.concat(dates)
    per_file.append({"file": z.name, "rows": rows, "with_narrative": with_text,
                     "date_min": str(d.min().date()), "date_max": str(d.max().date())})
    print(per_file[-1], flush=True)

df = pd.concat(frames, ignore_index=True)
df["date_received"] = pd.to_datetime(df["date_received"], errors="coerce")
Path(args.out).parent.mkdir(parents=True, exist_ok=True)
df.to_parquet(args.out, index=False)

total_rows = sum(f["rows"] for f in per_file)
profile = {
    "source": "CFPB Consumer Complaint Database Narratives Archive (FOIA)",
    "source_page": "https://www.consumerfinance.gov/foia-requests/foia-electronic-reading-room/"
                   "cfpb-consumer-complaint-database-narratives-archive/",
    "files": per_file,
    "total_rows": total_rows,
    "total_with_narrative": len(df),
    "unique_complaint_ids_with_narrative": int(df["complaint_id"].nunique()),
    "missing_ratio_all_rows": {COLUMNS[c]: round(float(v) / total_rows, 4)
                               for c, v in missing_by_col.items()},
    "date_min": str(df["date_received"].min().date()),
    "date_max": str(df["date_received"].max().date()),
}
Path(args.report).mkdir(parents=True, exist_ok=True)
(Path(args.report) / "raw_profile.json").write_text(json.dumps(profile, indent=2, ensure_ascii=False))
print(json.dumps({k: v for k, v in profile.items() if k != "files"}, indent=2, ensure_ascii=False))
