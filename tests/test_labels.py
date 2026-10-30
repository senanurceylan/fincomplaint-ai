"""Etiket eşleme kuralları: v1 korunur, v2 düzeltmeleri yalnızca hedeflenen ürün/alt ürün çiftlerini değiştirir."""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fincomplaint.prepare import PRODUCT_MAP, SUB_PRODUCT_OVERRIDES_V2, add_labels, map_labels  # noqa: E402

CLASSES = {"Kredi raporu", "Borç tahsilatı", "Konut kredisi", "Kredi kartı", "Banka hesabı",
           "Para transferi", "Öğrenci kredisi", "Taşıt kredisi", "Bireysel kredi"}


def labels(rows, version):
    df = pd.DataFrame(rows, columns=["product", "sub_product"])
    return map_labels(df["product"], df["sub_product"], version).tolist()


def test_all_targets_are_known_classes():
    assert set(PRODUCT_MAP.values()) == CLASSES
    assert {v for v in SUB_PRODUCT_OVERRIDES_V2.values() if v is not None} <= CLASSES
    assert {p for p, _ in SUB_PRODUCT_OVERRIDES_V2} <= set(PRODUCT_MAP)


@pytest.mark.parametrize("sub", ["Vehicle loan", "Vehicle lease"])
def test_consumer_loan_vehicle_is_vehicle_in_v2_only(sub):
    assert labels([("Consumer Loan", sub)], "v1") == ["Bireysel kredi"]
    assert labels([("Consumer Loan", sub)], "v2") == ["Taşıt kredisi"]


@pytest.mark.parametrize("sub", ["Installment loan", "Title loan", "Pawn loan", "Personal line of credit"])
def test_other_consumer_loans_stay_personal(sub):
    assert labels([("Consumer Loan", sub)], "v2") == ["Bireysel kredi"]


def test_credit_repair_and_debt_settlement_excluded_in_every_period():
    rows = [("Credit reporting, credit repair services, or other personal consumer reports", "Credit repair services"),
            ("Money transfer, virtual currency, or money service", "Debt settlement"),
            ("Debt or credit management", "Credit repair services"),       # 2023 sonrası karşılığı
            ("Debt or credit management", "Debt settlement")]
    assert all(pd.isna(x) for x in labels(rows, "v2"))


def test_refund_anticipation_and_mobile_wallet_follow_later_taxonomy():
    rows = [("Money transfer, virtual currency, or money service", "Refund anticipation check"),
            ("Prepaid card", "Mobile wallet")]
    assert labels(rows, "v2") == ["Bireysel kredi", "Para transferi"]
    assert labels(rows, "v1") == ["Para transferi", "Kredi kartı"]


def test_v2_changes_only_override_pairs():
    rows = [(p, s) for p in PRODUCT_MAP for s in ["Credit reporting", "Loan", "Checking account", None]]
    rows += list(SUB_PRODUCT_OVERRIDES_V2)
    v1, v2 = labels(rows, "v1"), labels(rows, "v2")
    changed = {rows[i] for i in range(len(rows)) if not (v1[i] == v2[i] or (pd.isna(v1[i]) and pd.isna(v2[i])))}
    assert changed == set(SUB_PRODUCT_OVERRIDES_V2)


def test_unknown_product_and_version():
    assert pd.isna(labels([("Other financial service", "Check cashing")], "v2")[0])
    with pytest.raises(ValueError):
        labels([("Mortgage", None)], "v3")
    with pytest.raises(ValueError):
        map_labels(pd.Series(["Mortgage"]), None, "v2")


def test_add_labels_drops_excluded_rows():
    df = pd.DataFrame({"product": ["Consumer Loan", "Money transfer, virtual currency, or money service"],
                       "sub_product": ["Vehicle loan", "Debt settlement"],
                       "narrative": ["my car loan payment was misapplied"] * 2})
    out = add_labels(df, "v2")
    assert out["label"].tolist() == ["Taşıt kredisi"]
