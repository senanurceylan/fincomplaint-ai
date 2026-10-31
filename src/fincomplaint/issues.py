"""Sorun (Issue) etiketlerinin yıllar arasında uyumlaştırılması ve ürün içinde etiket uzayının kurulması.

CFPB sorun adlarını 2017 ve 2023'te değiştirdi. Aynı anlama gelen eski/yeni adlar tek bir kanonik ada
toplanır; kanıt: 2017-2025 havuzunda adların hangi yıllarda göründüğü ve 2023 öncesi alt sorunlar.
Ürün içinde eğitim döneminde yeterli örneği olmayan sorunlar "Diğer" olur; test dönemindeki etiket uzayı
yalnızca eğitimden belirlenir.
"""
from __future__ import annotations

import pandas as pd

OTHER = "Diğer"
INVESTIGATION = "Problem with a company's investigation into an existing problem"

# Tüm ürünlerde geçerli yeniden adlandırmalar
ISSUE_MAP = {
    # Soruşturma: 2017 eski ad, 2017-2023 kredi raporu şirketine özel ad, 2023 sonrası genel ad
    "Credit reporting company's investigation": INVESTIGATION,
    "Problem with a credit reporting company's investigation into an existing problem": INVESTIGATION,
    "Problem with a company's investigation into an existing issue": INVESTIGATION,
    "Incorrect information on credit report": "Incorrect information on your report",
    "Improper use of my credit report": "Improper use of your report",
    "Unable to get credit report/credit score": "Unable to get your credit report or credit score",
    "Credit monitoring or identity protection": "Credit monitoring or identity theft protection services",
    "Identity theft protection or other monitoring services": "Credit monitoring or identity theft protection services",
    # 2017'deki "my/I" ve "your/you" sürümleri
    "Problems caused by my funds being low": "Problem caused by your funds being low",
    "Charged fees or interest I didn't expect": "Charged fees or interest you didn't expect",
    "Received a loan I didn't apply for": "Received a loan you didn't apply for",
    "Was approved for a loan, but didn't receive money": "Was approved for a loan, but didn't receive the money",
    "Can't contact lender": "Can't contact lender or servicer",
    "Dealing with my lender or servicer": "Dealing with your lender or servicer",
    "Can't repay my loan": "Struggling to repay your loan",
    "Trouble using the card": "Trouble using your card",
    "Problem with an overdraft": "Problem with overdraft",
    "Cont'd attempts collect debt not owed": "Attempts to collect debt not owed",
}

# Ürüne özel: 2023'te ayrılan yeni sorunlar, 2023 öncesi alt sorunlarıyla bulundukları üst soruna geri bağlanır.
ISSUE_MAP_BY_PRODUCT = {
    # 2017-2022'de geri alma alt sorunları "Struggling to pay your loan" altındaydı
    ("Taşıt kredisi", "Repossession"): "Struggling to pay your loan",
    # Alt sorunları ("Frequent or repeated messages" vb.) önceden "Communication tactics" altındaydı
    ("Borç tahsilatı", "Electronic communications"): "Communication tactics",
}


def harmonize_issue(label: pd.Series, issue: pd.Series) -> pd.Series:
    out = issue.map(lambda x: ISSUE_MAP.get(x, x))
    for (lab, old), new in ISSUE_MAP_BY_PRODUCT.items():
        out = out.mask((label == lab) & (out == old), new)
    return out


def issue_space(train: pd.DataFrame, min_count: int) -> dict[str, set[str]]:
    """Her ürün için eğitimde en az min_count örneği olan uyumlaştırılmış sorunlar."""
    counts = train.groupby(["label", "issue_h"]).size()
    counts = counts[counts >= min_count]
    return {lab: set(counts.loc[lab].index) for lab in counts.index.get_level_values(0).unique()}


def apply_space(df: pd.DataFrame, space: dict[str, set[str]]) -> pd.Series:
    """Uzay dışındaki sorunlar (nadir veya eğitimde hiç görülmemiş) "Diğer" olur."""
    keep = [iss in space.get(lab, set()) for lab, iss in zip(df["label"], df["issue_h"])]
    return df["issue_h"].where(keep, OTHER)
