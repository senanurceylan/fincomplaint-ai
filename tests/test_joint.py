"""Uçtan uca iki aşamalı karar modülünün birim ve entegrasyon testleri. Veri yapaydır."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fincomplaint.decision import AUTO_ROUTE, HUMAN_REVIEW  # noqa: E402
from fincomplaint.joint import (IssueConfCalibrator, JointDecisionPolicy, cascade_predict,  # noqa: E402
                                clopper_pearson_interval, clopper_pearson_upper, fit_meta,
                                issue_proba_all_products, joint_predict, meta_features, select_class_thresholds,
                                select_threshold, select_two_thresholds)
from fincomplaint.two_stage import IssueStage  # noqa: E402

GRID = np.round(np.arange(0.05, 1.0, 0.05), 2)


def test_clopper_pearson_bounds():
    assert clopper_pearson_upper(0, 0) == 1.0
    assert clopper_pearson_upper(5, 5) == 1.0
    # 0 hata / 100 kayıt: %95 üst sınır ~ %2,95 (kurala göre 1 - 0.05**(1/100))
    assert clopper_pearson_upper(0, 100) == pytest.approx(1 - 0.05 ** (1 / 100), rel=1e-6)
    lo, hi = clopper_pearson_interval(10, 100)
    assert lo < 0.10 < hi


def test_select_threshold_refuses_when_target_unreachable():
    rng = np.random.default_rng(0)
    score = rng.uniform(size=2000)
    correct = rng.uniform(size=2000) < 0.7            # her eşikte hata ~%30
    r = select_threshold(score, correct, 0.05, 0.05, GRID)
    assert r["threshold"] == float("inf") and r["n_auto"] == 0


def test_select_threshold_respects_min_n_and_bound():
    score = np.r_[np.full(20, 0.99), np.full(1000, 0.5)]
    correct = np.r_[np.ones(20, bool), np.zeros(1000, bool)]
    # 20 kusursuz kayıt min_n = 30'un altında: güvence verilemez
    assert select_threshold(score, correct, 0.05, 0.05, GRID, min_n=30)["threshold"] == float("inf")
    score = np.r_[np.full(500, 0.95), np.full(1000, 0.5)]
    correct = np.r_[np.ones(500, bool), np.zeros(1000, bool)]
    r = select_threshold(score, correct, 0.05, 0.05, GRID)
    assert r["threshold"] == pytest.approx(0.95) and r["n_auto"] == 500 and r["ucb"] <= 0.05


def test_two_thresholds_need_both_conditions():
    n = 3000
    rng = np.random.default_rng(1)
    s1, s2 = rng.uniform(size=n), rng.uniform(size=n)
    correct = (s1 > 0.6) & (s2 > 0.6)                 # yalnızca ikisi de yüksekse doğru
    r = select_two_thresholds(s1, s2, correct, 0.05, 0.05, GRID, GRID)
    t1, t2 = r["threshold"]
    assert t1 >= 0.6 and t2 >= 0.6 and r["ucb"] <= 0.05


def test_class_thresholds_block_small_groups():
    score = np.r_[np.full(2000, 0.95), np.full(10, 0.95)]
    group = np.array(["büyük"] * 2000 + ["küçük"] * 10)
    correct = np.ones(2010, bool)
    r = select_class_thresholds(score, group, correct, ["büyük", "küçük"], 0.05, 0.05, GRID, min_n=30)
    assert r["büyük"]["threshold"] < 1 and r["küçük"]["threshold"] == float("inf")


def _issue_all():
    # 2 ürün; P ürünü 2, Q ürünü 3 sorunlu
    return {"P": (np.array(["p1", "p2"]), np.array([[0.9, 0.1], [0.5, 0.5]])),
            "Q": (np.array(["q1", "q2", "q3"]), np.array([[0.4, 0.3, 0.3], [0.98, 0.01, 0.01]]))}


def test_joint_predict_accounts_for_product_uncertainty():
    prod = np.array([[0.55, 0.45], [0.55, 0.45]])
    jp = joint_predict(prod, ["P", "Q"], _issue_all())
    # kayıt 0: P*0,9=0,495 > Q*0,4=0,18 -> (P, p1)
    assert (jp.loc[0, "product"], jp.loc[0, "issue"]) == ("P", "p1")
    assert jp.loc[0, "joint_score"] == pytest.approx(0.495)
    assert jp.loc[0, "joint_margin"] == pytest.approx(0.495 - 0.18)
    # kayıt 1: kademeli yöntem P'yi seçer (0,55); ortak çözümleme Q*0,98=0,441 > P*0,5=0,275 -> (Q, q1)
    assert (jp.loc[1, "product"], jp.loc[1, "issue"]) == ("Q", "q1")
    cp = cascade_predict(prod, ["P", "Q"], _issue_all())
    assert cp["product"].tolist() == ["P", "P"] and cp["issue"].tolist() == ["p1", "p1"]
    assert cp["product_margin"].tolist() == pytest.approx([0.1, 0.1])


def test_joint_score_is_probability_and_bounded_by_product():
    rng = np.random.default_rng(2)
    prod = rng.dirichlet(np.ones(2), size=50)
    ia = {"P": (np.array(["a", "b"]), rng.dirichlet(np.ones(2), size=50)),
          "Q": (np.array(["c", "d", "e"]), rng.dirichlet(np.ones(3), size=50))}
    jp = joint_predict(prod, ["P", "Q"], ia)
    assert ((jp["joint_score"] > 0) & (jp["joint_score"] <= prod.max(1) + 1e-12)).all()
    assert (jp["joint_margin"] >= 0).all()


def test_issue_conf_calibrator_is_per_product():
    prod = np.array(["P"] * 4 + ["Q"] * 4)
    conf = np.array([0.2, 0.4, 0.6, 0.8] * 2)
    correct = np.array([0, 0, 1, 1, 0, 0, 0, 0], bool)
    cal = IssueConfCalibrator().fit(prod, conf, correct)
    out = cal.transform(np.array(["P", "Q", "R"]), np.array([0.8, 0.8, 0.8]))
    assert out.tolist() == [1.0, 0.0, 0.0]          # bilinmeyen ürün: güven 0


def _toy_corpus():
    rows = []
    for prod, issues in {"Kart": ["ücret", "çalıntı"], "Rapor": ["hatalı", "izinsiz"]}.items():
        for iss in issues:
            for k in range(40):
                rows.append({"label": prod, "issue_y": iss,
                             "text": f"{prod.lower()} sorunu {iss} kelime{k % 5} ek{k % 3}"})
    return pd.DataFrame(rows)


class _ToyProductModel:
    """Metinde ürün adını arayan basit, kalibre sayılan ürün modeli (entegrasyon testi için)."""
    classes_ = np.array(["Kart", "Rapor"])

    def predict_proba(self, texts):
        # "kelime0" içeren metinlerde ürün karıştırılır: ortak doğrulukta hem doğru hem yanlış örnek olsun
        p = np.array([[0.9, 0.1] if "kart" in t else [0.2, 0.8] for t in texts])
        flip = np.array(["kelime0" in t for t in texts])
        p[flip] = p[flip][:, ::-1]
        return p


def test_policy_end_to_end_and_saved_policy_gives_same_decisions(tmp_path):
    df = _toy_corpus()
    stage = IssueStage().fit(df["text"], df["label"], df["issue_y"], max_features=500)
    pm = _ToyProductModel()
    pp = pm.predict_proba(df["text"])
    ia = issue_proba_all_products(stage, df["text"])
    jp, cp = joint_predict(pp, pm.classes_, ia), cascade_predict(pp, pm.classes_, ia)
    ok = (jp["product"].to_numpy() == df["label"].to_numpy()) & (jp["issue"].to_numpy() == df["issue_y"].to_numpy())
    X = meta_features(pp, pm.classes_, jp, cp)
    assert X.shape == (len(df), 8 + 2) and np.isfinite(X).all()
    meta = fit_meta(X, ok)
    pol = JointDecisionPolicy(pm, stage, "C2_joint_meta", meta, threshold=0.5)
    dec = pol.decide(df["text"].str.upper())          # decide ham metni temizler (küçük harf)
    assert set(dec["decision"]) <= {AUTO_ROUTE, HUMAN_REVIEW}
    assert set(dec.columns) == {"product", "issue", "confidence", "decision"}
    pol.save(tmp_path / "p.joblib")
    again = JointDecisionPolicy.load(tmp_path / "p.joblib").decide(df["text"].str.upper())
    pd.testing.assert_frame_equal(dec, again)
    # inf eşik: hepsi uzmana (güvence verilemeyen durum)
    pol.threshold = float("inf")
    assert (pol.decide_clean(df["text"])["decision"] == HUMAN_REVIEW).all()
    # sınıf eşiği: yalnızca Kart otomatik olabilir
    pol.threshold, pol.class_thresholds = 0.0, {"Kart": 0.0, "Rapor": float("inf")}
    d = pol.decide_clean(df["text"])
    assert (d.loc[d["product"] == "Rapor", "decision"] == HUMAN_REVIEW).all()
