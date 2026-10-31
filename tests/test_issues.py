"""Sorun uyumlaştırma ve iki aşamalı sınıflandırma birim testleri. Veri yapaydır."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fincomplaint.issues import (INVESTIGATION, ISSUE_MAP, ISSUE_MAP_BY_PRODUCT, OTHER,  # noqa: E402
                                 apply_space, harmonize_issue, issue_space)
from fincomplaint.two_stage import IssueStage  # noqa: E402


def test_investigation_names_merge_across_years():
    old = ["Credit reporting company's investigation",
           "Problem with a credit reporting company's investigation into an existing problem",
           "Problem with a company's investigation into an existing issue", INVESTIGATION]
    out = harmonize_issue(pd.Series(["Kredi raporu"] * 4), pd.Series(old))
    assert set(out) == {INVESTIGATION}


def test_map_has_no_chains_and_targets_are_canonical():
    assert not set(ISSUE_MAP.values()) & set(ISSUE_MAP)       # tek adımda kanonik ada gider


def test_product_specific_mapping_only_applies_to_its_product():
    labels = pd.Series(["Taşıt kredisi", "Bireysel kredi", "Borç tahsilatı", "Kredi kartı"])
    issues = pd.Series(["Repossession", "Repossession", "Electronic communications", "Electronic communications"])
    out = harmonize_issue(labels, issues).tolist()
    assert out == ["Struggling to pay your loan", "Repossession", "Communication tactics", "Electronic communications"]
    assert all(new for new in ISSUE_MAP_BY_PRODUCT.values())


def test_issue_space_uses_train_counts_and_rest_is_other():
    train = pd.DataFrame({"label": ["A"] * 5 + ["B"] * 3, "issue_h": ["x"] * 4 + ["y"] + ["z"] * 3})
    space = issue_space(train, min_count=3)
    assert space == {"A": {"x"}, "B": {"z"}}
    test = pd.DataFrame({"label": ["A", "A", "B", "C"], "issue_h": ["x", "new", "z", "x"]})
    assert apply_space(test, space).tolist() == ["x", OTHER, "z", OTHER]


def test_issue_stage_routes_by_product():
    rng = np.random.default_rng(0)
    words = {("A", "x"): "fee charge interest", ("A", "y"): "closed account branch",
             ("B", "z"): "loan car repossess"}
    rows = []
    for (p, i), w in words.items():
        for _ in range(60):
            rows.append((p, i, " ".join(rng.choice(w.split(), 6))))
    df = pd.DataFrame(rows, columns=["label", "issue", "text"])
    stage = IssueStage().fit(df["text"], df["label"], df["issue"], max_features=1000)
    pred, conf = stage.predict(["fee interest charge fee", "car loan loan", "anything"], ["A", "B", "UNKNOWN"])
    assert pred.tolist() == ["x", "z", OTHER]
    assert conf[1] == 1.0 and conf[2] == 0.0          # B'nin tek sorunu var; bilinmeyen ürün güven 0
