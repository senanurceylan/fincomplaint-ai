"""CFPB şikâyet verisini indirme ve okuma.

İki yol var:
1. CFPB arama API'si (format=csv): yıl yıl, yalnızca metinli kayıtlar.
2. Elle indirilmiş dosya: complaints.csv veya complaints.csv.zip (CFPB'nin tam dökümü).
"""
from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pandas as pd
import requests

API_URL = "https://www.consumerfinance.gov/data-research/consumer-complaints/search/api/v1/"

# CFPB dökümündeki sütun adlarını kısa adlara çeviriyoruz.
COLUMNS = {
    "Date received": "date_received",
    "Product": "product",
    "Sub-product": "sub_product",
    "Issue": "issue",
    "Sub-issue": "sub_issue",
    "Consumer complaint narrative": "narrative",
    "Company": "company",
    "State": "state",
    "Company response to consumer": "company_response",
    "Timely response?": "timely",
    "Complaint ID": "complaint_id",
}


def fetch_year(year: int, size: int, timeout: int = 300) -> pd.DataFrame:
    """Bir yılın metinli şikâyetlerinden en fazla `size` tanesini API'den çeker."""
    params = {
        "format": "csv",
        "has_narrative": "true",
        "date_received_min": f"{year}-01-01",
        "date_received_max": f"{year}-12-31",
        "size": size,
        "no_aggs": "true",
        "sort": "created_date_desc",
    }
    resp = requests.get(API_URL, params=params, timeout=timeout)
    resp.raise_for_status()
    return normalize(pd.read_csv(io.StringIO(resp.text), dtype=str))


def fetch_sample(years: list[int], per_year: int) -> pd.DataFrame:
    frames = []
    for year in years:
        df = fetch_year(year, per_year)
        print(f"{year}: {len(df):,} kayıt")
        frames.append(df)
    return pd.concat(frames, ignore_index=True)


def read_local(path: str | Path, nrows: int | None = None) -> pd.DataFrame:
    """complaints.csv veya complaints.csv.zip dosyasını okur, metinsiz kayıtları atar."""
    path = Path(path)
    usecols = list(COLUMNS)
    if path.suffix == ".zip":
        with zipfile.ZipFile(path) as zf:
            name = next(n for n in zf.namelist() if n.endswith(".csv"))
            with zf.open(name) as fh:
                df = pd.read_csv(fh, dtype=str, usecols=lambda c: c in usecols, nrows=nrows)
    else:
        df = pd.read_csv(path, dtype=str, usecols=lambda c: c in usecols, nrows=nrows)
    return normalize(df)


ARCHIVE_PAGE = ("https://www.consumerfinance.gov/foia-requests/foia-electronic-reading-room/"
                "cfpb-consumer-complaint-database-narratives-archive/")


def iter_archive_zip(path: str | Path, chunksize: int = 200_000):
    """FOIA arşiv zip'ini (CCDB_Export_*.zip) parça parça okur; metinsiz kayıtlar dahil, ham haliyle."""
    with zipfile.ZipFile(path) as zf:
        name = next(n for n in zf.namelist() if n.lower().endswith(".csv"))
        with zf.open(name) as fh:
            yield from pd.read_csv(fh, dtype=str, usecols=lambda c: c in COLUMNS,
                                   chunksize=chunksize, keep_default_na=False, na_values=[""])


def normalize(df: pd.DataFrame) -> pd.DataFrame:
    df = df.rename(columns=COLUMNS)
    df = df[[c for c in COLUMNS.values() if c in df.columns]]
    df = df.dropna(subset=["narrative", "product"])
    df = df[df["narrative"].str.strip().str.len() > 0]
    df["date_received"] = pd.to_datetime(df["date_received"], errors="coerce")
    return df.dropna(subset=["date_received"]).reset_index(drop=True)
