"""Aşama 1 doğrulaması: veri sayıları, kümeler arası tekrar, yıl bazlı sonuçlar ve model kaydet/yükle testi.

Çalıştır: python scripts/validate_phase1.py
Çıktı:    reports/validation/phase1_validation.json
"""
import argparse
import hashlib
import json
import platform
import sys
import tempfile
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.metrics import accuracy_score, f1_score

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fincomplaint.data import normalize  # noqa: E402
from fincomplaint.inference import load_model, predict  # noqa: E402
from fincomplaint.prepare import add_labels, time_split  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("--data", default="data/subset_v2.parquet")
parser.add_argument("--label-version", default="v2", choices=["v1", "v2"])
parser.add_argument("--model", default="reports/v2/baseline/model.joblib")
parser.add_argument("--metrics", default="reports/v2/baseline/metrics.json")
parser.add_argument("--train-end", default="2020-12-31")
parser.add_argument("--valid-end", default="2021-12-31")
parser.add_argument("--out", default="reports/v2/validation/phase1_validation.json")
args = parser.parse_args()


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


raw = pd.read_parquet(args.data)
df = add_labels(normalize(raw), args.label_version)
res = {"label_version": args.label_version, "data_file": args.data, "data_sha256": sha256(args.data), "model_sha256": sha256(args.model)}

# 1. Benzersizlik
res["records"] = {
    "subset_rows": len(raw),
    "after_labeling_and_filters": len(df),
    "unique_complaint_id": int(df["complaint_id"].nunique()),
    "unique_clean_text": int(df["text"].nunique()),
    "unique_raw_narrative": int(df["narrative"].nunique()),
}

# 2. Küme bazında kayıt ve sınıf sayıları
train, valid, test = time_split(df, args.train_end, args.valid_end)
parts = {"train": train, "valid": valid, "test": test}
res["splits"] = {n: {"rows": len(p), "date_min": str(p["date_received"].min().date()),
                     "date_max": str(p["date_received"].max().date()),
                     "class_counts": p["label"].value_counts().to_dict()} for n, p in parts.items()}
res["n_classes"] = int(df["label"].nunique())
res["target"] = "product (9 sınıfa birleştirilmiş CFPB Product alanı)"

# 6. Kümeler arası aynı metin / aynı şikâyet
overlap = {}
for a, b in [("train", "valid"), ("train", "test"), ("valid", "test")]:
    pa, pb = parts[a], parts[b]
    overlap[f"{a}-{b}"] = {
        "complaint_id": len(set(pa["complaint_id"]) & set(pb["complaint_id"])),
        "clean_text": len(set(pa["text"]) & set(pb["text"])),
        "raw_narrative": len(set(pa["narrative"]) & set(pb["narrative"])),
    }
res["cross_split_overlap"] = overlap

# 3, 5. Kayıtlı modeli yükle, ham metinden yeniden tahmin et, yıl bazlı sonuçlar
model = load_model(args.model)
res["model"] = {"steps": [type(s).__name__ for _, s in model.steps],
                "params": {k: str(v) for k, v in model.get_params().items()
                           if k.split("__")[-1] in {"ngram_range", "min_df", "max_features", "sublinear_tf",
                                                     "C", "class_weight", "max_iter", "solver"}},
                "classes": model.classes_.tolist()}
pred, conf = predict(model, test["narrative"])
y = test["label"].to_numpy()
saved = json.loads(Path(args.metrics).read_text())["time_split"]
res["test_recomputed"] = {
    "accuracy": float(accuracy_score(y, pred)),
    "macro_f1": float(f1_score(y, pred, average="macro")),
    "saved_accuracy": saved["accuracy"],
    "saved_macro_f1": saved["macro_f1"],
}
res["test_recomputed"]["matches_saved"] = bool(
    abs(res["test_recomputed"]["accuracy"] - saved["accuracy"]) < 1e-12
    and abs(res["test_recomputed"]["macro_f1"] - saved["macro_f1"]) < 1e-12)
years = test["date_received"].dt.year.to_numpy()
res["by_test_year"] = {
    int(yr): {"rows": int((years == yr).sum()),
              "accuracy": float(accuracy_score(y[years == yr], pred[years == yr])),
              "macro_f1": float(f1_score(y[years == yr], pred[years == yr], average="macro")),
              "classes_present": int(len(set(y[years == yr])))}
    for yr in sorted(set(years))}

# 7. Kaydet -> yeniden yükle -> aynı tahmin
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "model.joblib"
    joblib.dump(model, path)
    reloaded = load_model(path)
    p2, c2 = predict(reloaded, test["narrative"])
res["reload_test"] = {"rows": len(test), "identical_predictions": bool((p2 == pred).all()),
                      "max_confidence_diff": float(np.abs(c2 - conf).max())}

res["environment"] = {"python": platform.python_version(), "pandas": pd.__version__,
                      "scikit-learn": sklearn.__version__, "numpy": np.__version__}

Path(args.out).parent.mkdir(parents=True, exist_ok=True)
Path(args.out).write_text(json.dumps(res, indent=2, ensure_ascii=False))
print(json.dumps(res, indent=2, ensure_ascii=False))
