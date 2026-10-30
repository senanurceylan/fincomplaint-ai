"""Kodun uçtan uca çalıştığını gösteren duman testi. Veri yapaydır; çıkan rakamlar anlamsızdır."""
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fincomplaint.metrics import coverage_at, expected_calibration_error, threshold_for_error  # noqa: E402
from fincomplaint.prepare import add_labels, clean_text  # noqa: E402

WORDS = {
    "Mortgage": "escrow loan servicer foreclosure payment home",
    "Credit card": "card charge interest statement dispute merchant",
    "Debt collection": "collector debt calls owe agency harass",
    "Credit reporting, credit repair services, or other personal consumer reports": "report bureau inaccurate score equifax account",
}


def fake_data(n=1200, seed=0):
    rng = np.random.default_rng(seed)
    products = rng.choice(list(WORDS), n)
    texts = [" ".join(rng.choice(WORDS[p].split(), 12)) + " XXXX {$100.00}" for p in products]
    dates = pd.to_datetime("2017-01-01") + pd.to_timedelta(rng.integers(0, 365 * 8, n), unit="D")
    return pd.DataFrame({"date_received": dates, "product": products, "narrative": texts,
                         "complaint_id": [str(i) for i in range(n)], "sub_product": None})


def test_clean_text():
    assert clean_text("I paid XXXX  {$1,200.00} Late") == "i paid para late"


def test_labels_merge_old_and_new_product_names():
    df = pd.DataFrame({"product": ["Credit reporting", "Credit reporting or other personal consumer reports"],
                       "sub_product": [None, "Credit reporting"],
                       "narrative": ["a" * 30] * 2, "date_received": pd.to_datetime(["2015-01-01"] * 2)})
    assert add_labels(df)["label"].nunique() == 1


def test_selective_metrics():
    conf = np.array([0.99, 0.9, 0.8, 0.6, 0.5])
    ok = np.array([True, True, True, False, False])
    thr = threshold_for_error(conf, ok, 0.0)
    assert thr == 0.8
    assert coverage_at(conf, ok, thr)["coverage"] == 0.6
    assert 0 <= expected_calibration_error(conf, ok) <= 1


def test_train_script_runs(tmp_path):
    data = tmp_path / "sample.parquet"
    fake_data().to_parquet(data)
    out = tmp_path / "rep"
    subprocess.run([sys.executable, str(ROOT / "scripts/train_baseline.py"), "--data", str(data), "--out", str(out)],
                   check=True)
    assert (out / "metrics.json").exists()


def test_model_roundtrip(tmp_path):
    """Model kaydedilip yeniden yüklendiğinde ham metinden aynı tahminleri vermeli."""
    import joblib
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline

    from fincomplaint.inference import load_model, predict

    df = add_labels(fake_data(400))
    model = make_pipeline(TfidfVectorizer(), LogisticRegression(max_iter=500)).fit(df["text"], df["label"])
    joblib.dump(model, tmp_path / "m.joblib")
    loaded = load_model(tmp_path / "m.joblib")
    raw = fake_data(50, seed=1)["narrative"]
    (p1, c1), (p2, c2) = predict(model, raw), predict(loaded, raw)
    assert (p1 == p2).all() and np.allclose(c1, c2)
