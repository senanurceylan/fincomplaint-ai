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

# Etiket sürümü v2: ürün adına ek olarak alt ürüne bakan düzeltmeler (2017-2025 havuzu taranarak bulundu).
# Değer None ise kayıt dışarıda bırakılır. v1 = yalnızca PRODUCT_MAP (Aşama 1-2 sonuçları bununla üretildi).
SUB_PRODUCT_OVERRIDES_V2 = {
    # Eski "Consumer Loan" ürünü taşıt kredilerini de içeriyordu; 2017 sonrası bunlar "Vehicle loan or lease".
    ("Consumer Loan", "Vehicle loan"): "Taşıt kredisi",
    ("Consumer Loan", "Vehicle lease"): "Taşıt kredisi",
    # Kredi onarımı 2017-2023'te kredi raporu ürünü altında, 2023 sonrası "Debt or credit management" altında
    # (dışarıda bırakılan ürün). Yıllar arası tutarlılık için her iki dönemde de dışarıda.
    ("Credit reporting, credit repair services, or other personal consumer reports", "Credit repair services"): None,
    # Borç yapılandırma 2017-2023'te para transferi altında, 2023 sonrası "Debt or credit management" altında.
    ("Money transfer, virtual currency, or money service", "Debt settlement"): None,
    # Vergi iadesi avansı 2023 sonrası "Tax refund anticipation loan or check" adıyla bireysel kredi altında.
    ("Money transfer, virtual currency, or money service", "Refund anticipation check"): "Bireysel kredi",
    # 2017 öncesi ön ödemeli kart altındaki mobil cüzdan, sonraki listede para transferi altında.
    ("Prepaid card", "Mobile wallet"): "Para transferi",
}
LABEL_VERSIONS = ("v1", "v2")
DEFAULT_LABEL_VERSION = "v2"


def map_labels(product: pd.Series, sub_product: pd.Series | None = None,
               version: str = DEFAULT_LABEL_VERSION) -> pd.Series:
    """CFPB ürün (ve v2'de alt ürün) alanından sınıf etiketi; eşlenemeyen veya dışlanan kayıtlar NaN."""
    if version not in LABEL_VERSIONS:
        raise ValueError(f"bilinmeyen etiket sürümü: {version}")
    label = product.map(PRODUCT_MAP)
    if version == "v2":
        if sub_product is None:
            raise ValueError("v2 etiketleri için alt ürün alanı gerekli")
        for (prod, sub), new in SUB_PRODUCT_OVERRIDES_V2.items():
            label = label.mask((product == prod) & (sub_product == sub), new)
    return label


# CFPB metinlerdeki kişisel bilgileri XXXX ile maskeliyor; bunlar anlam taşımıyor.
_MASK = re.compile(r"X{2,}")
_MONEY = re.compile(r"\{\$[\d,.]+\}")
_SPACE = re.compile(r"\s+")


def clean_text(text: str) -> str:
    text = _MASK.sub(" ", text)
    text = _MONEY.sub(" PARA ", text)
    return _SPACE.sub(" ", text).strip().lower()


def add_labels(df: pd.DataFrame, label_version: str = DEFAULT_LABEL_VERSION) -> pd.DataFrame:
    df = df.copy()
    df["label"] = map_labels(df["product"], df.get("sub_product"), label_version)
    unknown = df["label"].isna()
    if unknown.any():
        print(f"Eşlenmeyen/dışlanan kayıt ({unknown.sum():,}, etiket {label_version}):",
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
