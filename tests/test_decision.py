"""Kalibrasyon, eşik seçimi ve karar modülü birim testleri. Veri yapaydır; çıkan rakamlar anlamsızdır."""
import sys
from pathlib import Path

import numpy as np
import pytest
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from fincomplaint.calibration import (METHODS, brier_score, fit_calibrator, log_loss,  # noqa: E402
                                      out_of_fold_proba, reliability_bins)
from fincomplaint.decision import AUTO_ROUTE, HUMAN_REVIEW, DecisionPolicy  # noqa: E402
from fincomplaint.metrics import threshold_ucb, threshold_for_error  # noqa: E402
from fincomplaint.prepare import add_labels  # noqa: E402
from test_pipeline import fake_data  # noqa: E402


@pytest.fixture(scope="module")
def trained():
    df = add_labels(fake_data(900))
    train, valid = df.iloc[:600], df.iloc[600:]
    model = make_pipeline(TfidfVectorizer(), LogisticRegression(max_iter=500)).fit(train["text"], train["label"])
    return model, valid


def test_brier_and_log_loss_bounds():
    perfect = np.eye(3)
    assert brier_score(perfect, np.arange(3)) == 0
    assert brier_score(perfect, np.array([1, 2, 0])) == 2
    uniform = np.full((4, 4), 0.25)
    assert log_loss(uniform, np.arange(4)) == pytest.approx(np.log(4))


def test_reliability_bins_count_everything():
    conf = np.array([0.1, 0.55, 0.56, 0.95])
    bins = reliability_bins(conf, np.array([True, False, True, True]), bins=10)
    assert sum(b["n"] for b in bins) == 4
    assert [b for b in bins if b["lo"] == 0.5][0]["accuracy"] == 0.5


def test_ucb_threshold_is_more_conservative():
    rng = np.random.default_rng(0)
    conf = rng.uniform(0.3, 1, 30000)
    correct = rng.uniform(0, 1, 30000) < conf      # güven = doğruluk olasılığı
    emp = threshold_for_error(conf, correct, 0.05)
    cons = threshold_ucb(conf, correct, 0.05)
    assert emp <= cons < 1.0
    assert (~correct[conf >= cons]).mean() <= 0.05


def test_ucb_returns_one_when_nothing_is_safe():
    conf = np.full(100, 0.99)
    assert threshold_ucb(conf, np.zeros(100, dtype=bool), 0.05) == 1.0


@pytest.mark.parametrize("method", METHODS)
def test_calibrators_keep_class_order_and_sum_to_one(trained, method):
    model, valid = trained
    oof = out_of_fold_proba(model, valid["text"], valid["label"], method, n_splits=3)
    assert oof.shape == (len(valid), len(model.classes_))
    assert np.allclose(oof.sum(1), 1)
    cal = fit_calibrator(model, valid["text"].to_numpy(), valid["label"].to_numpy(), method)
    assert list(cal.classes_) == list(model.classes_)


def test_decision_policy_routes_by_threshold(trained, tmp_path):
    model, valid = trained
    cal = fit_calibrator(model, valid["text"].to_numpy(), valid["label"].to_numpy(), "temperature")
    policy = DecisionPolicy(cal, threshold=0.8)
    proba = np.array([[0.9, 0.05, 0.03, 0.02], [0.5, 0.3, 0.1, 0.1], [0.2, 0.2, 0.2, 0.4]])
    out = policy.decide_proba(proba)
    assert out["decision"].tolist() == [AUTO_ROUTE, HUMAN_REVIEW, HUMAN_REVIEW]
    assert out["label"].tolist()[0] == cal.classes_[0]

    policy.save(tmp_path / "p.joblib")
    loaded = DecisionPolicy.load(tmp_path / "p.joblib")
    raw = fake_data(30, seed=5)["narrative"]
    a, b = policy.decide(raw), loaded.decide(raw)
    assert a.equals(b)
    assert set(a["decision"]) <= {AUTO_ROUTE, HUMAN_REVIEW}


def test_threshold_one_sends_everything_to_review(trained):
    model, valid = trained
    policy = DecisionPolicy(fit_calibrator(model, None, None, "none"), threshold=1.01)
    assert (policy.decide(valid["narrative"])["decision"] == HUMAN_REVIEW).all()


def test_class_thresholds_protect_small_classes():
    from fincomplaint.metrics import class_thresholds_empirical, class_thresholds_ucb

    rng = np.random.default_rng(1)
    n = 20000
    pred = np.where(rng.uniform(size=n) < 0.995, 0, 1)          # sınıf 1 çok az örnekli
    conf = rng.uniform(0.3, 1, n)
    correct = rng.uniform(size=n) < conf
    correct[pred == 1] = True                                   # az örnekli sınıf gözlemde hatasız
    ucb = class_thresholds_ucb(conf, pred, correct, 2, 0.05, min_n=200)
    emp = class_thresholds_empirical(conf, pred, correct, 2, 0.05)
    assert ucb[1] == 1.0                                        # ~100 kayıtla güvence verilmez
    assert emp[1] < 0.5                                         # güvencesiz sürüm yanlış güven veriyor
    assert ucb[0] < 1.0
    auto = conf >= ucb[pred]
    assert (~correct[auto]).mean() <= 0.05
