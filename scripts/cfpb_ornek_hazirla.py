"""CFPB FOIA arşiv zip'lerinden metinli bir örneklem hazırlar (Mac'te çalıştırmak için).

Kurulum:  pip3 install pandas
Çalıştır: python3 cfpb_ornek_hazirla.py ~/Downloads/CCDB_Export_*.zip
Çıktı:    cfpb_ornek.csv.gz (yükleyeceğin dosya) ve ekranda kısa bir özet.
"""
import sys
import zipfile
from pathlib import Path

import pandas as pd

PER_YEAR = 15_000          # her yıldan en fazla bu kadar kayıt
OUT = "cfpb_ornek.csv.gz"
NEEDED = ["Date received", "Product", "Issue", "Consumer complaint narrative"]
KEEP = NEEDED + ["Sub-product", "Sub-issue", "Company", "State",
                 "Company response to consumer", "Timely response?", "Complaint ID"]

frames = []
for zpath in sys.argv[1:]:
    with zipfile.ZipFile(zpath) as zf:
        for name in zf.namelist():
            if not name.lower().endswith(".csv"):
                continue
            with zf.open(name) as fh:
                header = pd.read_csv(fh, nrows=0).columns.tolist()
            print(f"\n{Path(zpath).name} / {name}\n  sütunlar: {header}")
            missing = [c for c in NEEDED if c not in header]
            if missing:
                print(f"  UYARI: eksik sütun {missing}, bu dosya atlandı")
                continue
            total = kept = 0
            with zf.open(name) as fh:
                for chunk in pd.read_csv(fh, dtype=str, usecols=[c for c in KEEP if c in header],
                                         chunksize=200_000):
                    total += len(chunk)
                    chunk = chunk[chunk["Consumer complaint narrative"].fillna("").str.strip() != ""]
                    kept += len(chunk)
                    frames.append(chunk)
            print(f"  {total:,} satır, metinli {kept:,}")

if not frames:
    sys.exit("Hiç uygun kayıt bulunamadı. Ekrandaki sütun listesini Claude'a gönder.")

df = pd.concat(frames, ignore_index=True)
df["year"] = pd.to_datetime(df["Date received"], errors="coerce").dt.year
df = df.dropna(subset=["year"])
idx = [i for _, g in df.groupby("year")
       for i in g.sample(min(len(g), PER_YEAR), random_state=42).index]
sample = df.loc[idx]
sample.drop(columns="year").to_csv(OUT, index=False, compression="gzip")

print("\nYıllara göre metinli kayıt (tümü -> örneklem):")
print(pd.DataFrame({"tümü": df["year"].value_counts().sort_index(),
                    "örneklem": sample["year"].value_counts().sort_index()}).astype(int).to_string())
print(f"\n{len(sample):,} kayıt -> {OUT} ({Path(OUT).stat().st_size / 1e6:.1f} MB)")
