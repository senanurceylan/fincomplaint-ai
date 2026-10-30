"""Temel model: TF-IDF + Lojistik Regresyon, ürün sınıflandırma.

İki deney:
- rastgele bölme (klasik yaklaşım, iyimser rakam verir)
- zaman bölmesi (geçmişle eğit, geleceği test et; gerçek kullanıma yakın)
"""
import argparse
import json
import sys
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fincomplaint.metrics import coverage_at, expected_calibration_error, threshold_for_error  # noqa: E402
from fincomplaint.data import normalize  # noqa: E402
from fincomplaint.prepare import add_labels, time_split  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("--data", default="data/subset_v2.parquet")
parser.add_argument("--label-version", default="v2", choices=["v1", "v2"])
parser.add_argument("--train-end", default="2020-12-31")
parser.add_argument("--valid-end", default="2021-12-31")
parser.add_argument("--max-error", type=float, default=0.05)
parser.add_argument("--out", default="reports/v2/baseline")
args = parser.parse_args()


def build_model():
    return make_pipeline(
        TfidfVectorizer(ngram_range=(1, 2), min_df=3, max_features=200_000, sublinear_tf=True),
        LogisticRegression(max_iter=2000, C=4.0, class_weight="balanced"),
    )


def evaluate(model, valid, test):
    def scores(df):
        proba = model.predict_proba(df["text"])
        pred = model.classes_[proba.argmax(1)]
        return pred, proba.max(1), pred == df["label"].to_numpy()

    _, v_conf, v_ok = scores(valid)
    pred, conf, ok = scores(test)
    thr = threshold_for_error(v_conf, v_ok, args.max_error)  # eşik doğrulamada seçilir, testte ölçülür
    return {
        "n_train": None,
        "n_test": len(test),
        "accuracy": accuracy_score(test["label"], pred),
        "macro_f1": f1_score(test["label"], pred, average="macro"),
        "ece": expected_calibration_error(conf, ok),
        "selective": coverage_at(conf, ok, thr),
        "per_class": classification_report(test["label"], pred, output_dict=True, zero_division=0),
        "confusion": pd.DataFrame(confusion_matrix(test["label"], pred, labels=model.classes_),
                                  index=model.classes_, columns=model.classes_).to_dict(),
    }


def leakage_checks(model, train, valid, test, near=0.9, chunk=1000):
    """Eğitim ile doğrulama/test arasında ortak kayıt, birebir aynı metin veya çok benzer metin var mı?"""
    vec = model.named_steps["tfidfvectorizer"]
    x_train = vec.transform(train["text"]).T.tocsr()
    res = {}
    for name, part in [("valid", valid), ("test", test)]:
        x = vec.transform(part["text"])
        best = np.concatenate([(x[i:i + chunk] @ x_train).max(axis=1).toarray().ravel()
                               for i in range(0, x.shape[0], chunk)])
        res[name] = {
            "shared_complaint_ids": len(set(part["complaint_id"]) & set(train["complaint_id"])),
            "exact_text_in_train": int(part["text"].isin(set(train["text"])).sum()),
            f"near_duplicate_cosine_ge_{near}": int((best >= near).sum()),
            "max_cosine_median": float(np.median(best)),
        }
    res["date_order_ok"] = bool(train["date_received"].max() < valid["date_received"].min()
                                and valid["date_received"].max() < test["date_received"].min())
    return res


raw = (pd.read_parquet(args.data) if args.data.endswith(".parquet")
       else pd.read_csv(args.data, dtype=str))
df = add_labels(normalize(raw), args.label_version)
print(f"{len(df):,} kayıt, {df['label'].nunique()} sınıf")
print(df["label"].value_counts().to_string())

results = {}

# 1) Zaman bölmesi
train, valid, test = time_split(df, args.train_end, args.valid_end)
t0 = time.time()
model = build_model().fit(train["text"], train["label"])
results["time_split"] = evaluate(model, valid, test)
results["time_split"]["n_train"] = len(train)
results["time_split"]["train_seconds"] = round(time.time() - t0, 1)
# yıl yıl doğruluk: kayma yıllar geçtikçe büyüyor mu?
by_year = {}
for year, g in test.groupby(test["date_received"].dt.year):
    by_year[int(year)] = accuracy_score(g["label"], model.predict(g["text"]))
results["time_split"]["accuracy_by_year"] = by_year
results["time_split"]["split_info"] = {
    n: {"rows": len(p), "date_min": str(p["date_received"].min().date()),
        "date_max": str(p["date_received"].max().date()),
        "label_share": p["label"].value_counts(normalize=True).round(4).to_dict()}
    for n, p in [("train", train), ("valid", valid), ("test", test)]}
results["time_split"]["leakage"] = leakage_checks(model, train, valid, test)

# 2) Rastgele bölme, aynı eğitim boyutuyla
rest, r_test = train_test_split(df, test_size=len(test), stratify=df["label"], random_state=42)
r_train, r_valid = train_test_split(rest, train_size=len(train), stratify=rest["label"], random_state=42)
r_model = build_model().fit(r_train["text"], r_train["label"])
results["random_split"] = evaluate(r_model, r_valid, r_test)
results["random_split"]["n_train"] = len(r_train)

out = Path(args.out)
out.mkdir(parents=True, exist_ok=True)
(out / "metrics.json").write_text(json.dumps(results, indent=2, ensure_ascii=False, default=float))
joblib.dump(model, out / "model.joblib")

for name, r in results.items():
    pd.DataFrame(r["per_class"]).T.round(4).to_csv(out / f"per_class_{name}.csv")
    s = r["selective"]
    print(f"\n[{name}] eğitim={r['n_train']:,} test={r['n_test']:,}")
    print(f"  doğruluk={r['accuracy']:.3f}  macro-F1={r['macro_f1']:.3f}  ECE={r['ece']:.3f}")
    print(f"  hata<=%{args.max_error*100:.0f} için eşik={s['threshold']:.2f}: "
          f"otomatik=%{s['coverage']*100:.1f} (hata %{(s['auto_error'] or 0)*100:.1f}), "
          f"uzmana=%{s['to_expert']*100:.1f}")
print("\nYıllara göre doğruluk (zaman bölmesi):",
      {y: round(a, 3) for y, a in results["time_split"]["accuracy_by_year"].items()})

print("\nSınıf bazlı sonuçlar (zaman bölmesi, test):")
print(pd.DataFrame(results["time_split"]["per_class"]).T.round(3).to_string())
print("\nSızıntı kontrolleri:", json.dumps(results["time_split"]["leakage"], indent=1))
