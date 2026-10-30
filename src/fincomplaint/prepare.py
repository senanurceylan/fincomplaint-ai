"""Etiket birleştirme, metin temizliği ve zamana göre bölme."""
from __future__ import annotations

import re

import pandas as pd

# CFPB 2017'de ürün listesini değiştirdi. Eski ve yeni adları aynı sınıfa topluyoruz,
# yoksa model aynı ürünü iki ayrı sınıf sanar.
PRODUCT_MAP = {
    "Credit reporting": "Kredi raporu",
    "Credit reporting, credit repair services, or other personal consumer reports": "Kredi raporu",
    "Credit reporting or other personal consumer reports": "Kredi raporu",
    "Debt collection": "Borç tahsilatı",
    # "Debt or credit management" (2023+) borç yapılandırma/kredi onarımı içeriyor; 2023 öncesi kredi onarımı
    # "Kredi raporu" altındaydı. Tek bir sınıfa güvenle eşlenemediği için dışarıda bırakılıyor.
    "Mortgage": "Konut kredisi",
    "Credit card": "Kredi kartı",
    "Prepaid card": "Kredi kartı",
    "Credit card or prepaid card": "Kredi kartı",
    "Bank account or service": "Banka hesabı",
    "Checking or savings account": "Banka hesabı",
    "Money transfers": "Para transferi",
    "Virtual currency": "Para transferi",
    "Money transfer, virtual currency, or money service": "Para transferi",
    "Student loan": "Öğrenci kredisi",
    "Vehicle loan or lease": "Taşıt kredisi",
    "Consumer Loan": "Bireysel kredi",
    "Payday loan": "Bireysel kredi",
    "Payday loan, title loan, or personal loan": "Bireysel kredi",
    "Payday loan, title loan, personal loan, or advance loan": "Bireysel kredi",
}

# CFPB metinlerdeki kişisel bilgileri XXXX ile maskeliyor; bunlar anlam taşımıyor.
_MASK = re.compile(r"X{2,}")
_MONEY = re.compile(r"\{\$[\d,.]+\}")
_SPACE = re.compile(r"\s+")


def clean_text(text: str) -> str:
    text = _MASK.sub(" ", text)
    text = _MONEY.sub(" PARA ", text)
    return _SPACE.sub(" ", text).strip().lower()


def add_labels(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["label"] = df["product"].map(PRODUCT_MAP)
    unknown = df["label"].isna()
    if unknown.any():
        print(f"Eşlenmeyen ürün adı ({unknown.sum():,} kayıt):",
              df.loc[unknown, "product"].value_counts().head(10).to_dict())
    df = df[~unknown]
    df["text"] = df["narrative"].map(clean_text)
    return df[df["text"].str.len() >= 20].reset_index(drop=True)


def time_split(df: pd.DataFrame, train_end: str, valid_end: str):
    """Geçmişle eğit, geleceği test et: rastgele bölmenin gizlediği zaman kaymasını görmek için."""
    d = df["date_received"]
    train = df[d <= train_end]
    valid = df[(d > train_end) & (d <= valid_end)]
    test = df[d > valid_end]
    return train, valid, test
