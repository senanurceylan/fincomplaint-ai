"""v1 ve v2 sonuçlarını karşılaştırır.

İki karşılaştırma:
- Kayıtlı sonuçlar: her sürüm kendi test kümesinde (v1 44.000, v2 43.934 kayıt).
- Ortak test: v2 test satırlarında (v2 etiketleriyle) v1 ve v2 modelleri birlikte; böylece fark yalnızca
  eğitim etiketlerinin düzeltilmesinden gelir.

Çalıştır: python scripts/compare_versions.py
Çıktı:    reports/v2/comparison_v1_v2.json
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score, recall_score

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fincomplaint.data import normalize  # noqa: E402
from fincomplaint.inference import load_model  # noqa: E402
from fincomplaint.metrics import expected_calibration_error  # noqa: E402
from fincomplaint.prepare import add_labels, time_split  # noqa: E402

V1 = {"metrics": "reports/baseline/metrics.json", "phase2": "reports/phase2/phase2_results.json",
      "model": "reports/baseline/model.joblib"}
V2 = {"metrics": "reports/v2/baseline/metrics.json", "phase2": "reports/v2/phase2/phase2_results.json",
      "model": "reports/v2/baseline/model.joblib"}


def load(p):
    return json.loads(Path(p).read_text())


res = {"saved": {}}
for name, v in [("v1", V1), ("v2", V2)]:
    m, p2 = load(v["metrics"]), load(v["phase2"])
    best = p2["selected_method"]
    cons = p2["decision_test"]["conservative_ucb"]
    res["saved"][name] = {
        "test_rows": m["time_split"]["n_test"],
        "accuracy": m["time_split"]["accuracy"], "macro_f1": m["time_split"]["macro_f1"],
        "ece_uncalibrated": m["time_split"]["ece"],
        "recall": {c: m["time_split"]["per_class"][c]["recall"] for c in m["time_split"]["per_class"]
                   if c not in ("accuracy", "macro avg", "weighted avg")},
        "calibration_method": best,
        "ece_calibrated": p2["methods"][best]["test"]["ece"],
        "brier_calibrated": p2["methods"][best]["test"]["brier"],
        "threshold": p2["thresholds"]["conservative_ucb"],
        "auto_route": {k: cons[k]["coverage"] for k in cons},
        "auto_error": {k: cons[k]["selective_error"] for k in cons},
        "selective_macro_f1": {k: cons[k]["selective_macro_f1"] for k in cons},
    }

df = add_labels(normalize(pd.read_parquet("data/subset_v2.parquet")), "v2")
_, _, test = time_split(df, "2020-12-31", "2021-12-31")
y = test["label"].to_numpy()
years = test["date_received"].dt.year.to_numpy()
common = {"rows": len(test)}
for name, v in [("v1_model", V1), ("v2_model", V2)]:
    model = load_model(v["model"])
    proba = model.predict_proba(test["text"])
    pred = model.classes_[proba.argmax(1)]
    labels = sorted(set(y))
    common[name] = {
        "accuracy": float(accuracy_score(y, pred)),
        "macro_f1": float(f1_score(y, pred, average="macro")),
        "ece": expected_calibration_error(proba.max(1), pred == y),
        "recall": dict(zip(labels, recall_score(y, pred, labels=labels, average=None).round(4).tolist())),
        "by_year": {int(yr): {"accuracy": float(accuracy_score(y[years == yr], pred[years == yr])),
                              "macro_f1": float(f1_score(y[years == yr], pred[years == yr], average="macro"))}
                    for yr in sorted(set(years))},
    }
res["common_test_v2_labels"] = common

out = Path("reports/v2/comparison_v1_v2.json")
out.write_text(json.dumps(res, indent=2, ensure_ascii=False))
print(json.dumps(res, indent=2, ensure_ascii=False))
