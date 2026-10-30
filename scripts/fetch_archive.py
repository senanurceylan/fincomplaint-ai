"""CFPB FOIA metin arşivindeki tüm CCDB_Export_*.zip dosyalarını data/raw/ altına indirir ve SHA256 yazar.

Arşiv sayfası: Aralık 2011 – 14 Ağustos 2026 arası yayımlanmış tüm şikâyetler (metinler dahil).
CFPB 14 Ağustos 2026'dan sonra ana veritabanında metin yayımlamıyor; metinli veri yalnızca bu arşivde.
"""
import argparse
import hashlib
import re
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fincomplaint.data import ARCHIVE_PAGE  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("--out", default="data/raw")
args = parser.parse_args()

out = Path(args.out)
out.mkdir(parents=True, exist_ok=True)
page = requests.get(ARCHIVE_PAGE, timeout=60).text
urls = sorted(set(re.findall(r"https://files\.consumerfinance\.gov/f/documents/CCDB_Export_[^\"]+\.zip", page)))
print(f"{len(urls)} zip bulundu")

sums = []
for url in urls:
    path = out / url.rsplit("/", 1)[1]
    if not path.exists():
        with requests.get(url, stream=True, timeout=600) as r:
            r.raise_for_status()
            with open(path, "wb") as fh:
                for block in r.iter_content(1 << 20):
                    fh.write(block)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    sums.append(f"{digest}  {path.name}")
    print(f"{path.name}: {path.stat().st_size / 1e6:.1f} MB")
(out / "SHA256SUMS").write_text("\n".join(sums) + "\n")
