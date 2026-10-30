"""Örneklem indir: python scripts/download.py --per-year 11000

Elle indirilmiş tam döküm varsa: python scripts/download.py --local complaints.csv.zip
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fincomplaint.data import fetch_sample, read_local  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("--years", default="2017-2025")
parser.add_argument("--per-year", type=int, default=11000)
parser.add_argument("--local", help="complaints.csv veya complaints.csv.zip yolu")
parser.add_argument("--out", default="data/sample.parquet")
args = parser.parse_args()

first, last = map(int, args.years.split("-"))
years = list(range(first, last + 1))

if args.local:
    df = read_local(args.local)
    df = df[df["date_received"].dt.year.isin(years)]
    df = (df.groupby(df["date_received"].dt.year, group_keys=False)
            .apply(lambda g: g.sample(min(len(g), args.per_year), random_state=42)))
else:
    df = fetch_sample(years, args.per_year)

Path(args.out).parent.mkdir(parents=True, exist_ok=True)
df.to_parquet(args.out, index=False)
print(f"Toplam {len(df):,} metinli kayıt -> {args.out}")
