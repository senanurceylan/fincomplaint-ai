"""Deneysel: tek (global) eşik ile sınıf başına eşiğin karşılaştırılması (veri v2).

Ana yöntem Sena'nın kararıyla isotonic; temperature karşılaştırma modeli. Ana karar politikası olarak
isotonic + global temkinli eşik `reports/v2/decision_main/` altına kaydedilir. Sınıf başına eşik
yalnızca deney olarak ölçülür, ana politikaya eklenmez.

Önceden sabitlenen ayarlar: hata hedefi %5, alpha 0,05, eşik ızgarası 0,01-0,99, min_n 30.
Tüm eşikler yalnızca 2021 doğrulama OOF olasılıklarıyla seçilir; test yalnızca ölçülür.

Çalıştır: python scripts/class_threshold_experiment.py
Çıktı:    reports/v2/class_thresholds/ ve reports/v2/decision_main/
"""
import argparse
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.metrics import f1_score  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fincomplaint.calibration import fit_calibrator, out_of_fold_proba  # noqa: E402
from fincomplaint.data import normalize  # noqa: E402
from fincomplaint.decision import DecisionPolicy  # noqa: E402
from fincomplaint.inference import load_model  # noqa: E402
from fincomplaint.metrics import (class_thresholds_empirical, class_thresholds_ucb,  # noqa: E402
                                  threshold_ucb)
from fincomplaint.prepare import add_labels, time_split  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("--data", default="data/subset_v2.parquet")
parser.add_argument("--label-version", default="v2", choices=["v1", "v2"])
parser.add_argument("--model", default="reports/v2/baseline/model.joblib")
parser.add_argument("--max-error", type=float, default=0.05)
parser.add_argument("--alpha", type=float, default=0.05)
parser.add_argument("--min-n", type=int, default=30)
parser.add_argument("--seed", type=int, default=42)
parser.add_argument("--out", default="reports/v2/class_thresholds")
parser.add_argument("--main-out", default="reports/v2/decision_main")
args = parser.parse_args()

out, main_out = Path(args.out), Path(args.main_out)
out.mkdir(parents=True, exist_ok=True)
main_out.mkdir(parents=True, exist_ok=True)

df = add_labels(normalize(pd.read_parquet(args.data)), args.label_version)
_, valid, test = time_split(df, "2020-12-31", "2021-12-31")
model = load_model(args.model)
classes = np.asarray(model.classes_)
K = len(classes)
idx = {c: i for i, c in enumerate(classes)}
yv, yt = valid["label"].map(idx).to_numpy(), test["label"].map(idx).to_numpy()
years = test["date_received"].dt.year.to_numpy()


def evaluate(proba, y, thr_per_class):
    """thr_per_class: her sınıf için eşik (global eşikte hepsi aynı)."""
    pred, conf = proba.argmax(1), proba.max(1)
    auto = conf >= thr_per_class[pred]
    r = {"n": int(len(y)), "coverage": float(auto.mean()),
         "auto_error": float((pred[auto] != y[auto]).mean()) if auto.any() else None,
         "selective_macro_f1": float(f1_score(y[auto], pred[auto], average="macro",
                                              labels=sorted(set(y[auto]) | set(pred[auto]))))
         if auto.any() else None,
         "human_review": int((~auto).sum())}
    per = []
    for c in range(K):
        true_c, pred_c = y == c, pred == c
        per.append({"class": classes[c], "support": int(true_c.sum()),
                    "recall": float((pred[true_c] == c).mean()) if true_c.any() else None,
                    "auto_share_of_true": float(auto[true_c].mean()) if true_c.any() else None,
                    "auto_predicted": int((pred_c & auto).sum()),
                    "auto_error_of_predicted": float((y[pred_c & auto] != c).mean()) if (pred_c & auto).any()
                    else None})
    r["per_class"] = per
    return r


res = {"settings": vars(args), "methods": {}}
for method in ["isotonic", "temperature"]:
    oof = out_of_fold_proba(model, valid["text"], valid["label"], method, seed=args.seed)
    cal = fit_calibrator(model, valid["text"].to_numpy(), valid["label"].to_numpy(), method)
    pt = cal.predict_proba(test["text"])
    v_pred, v_conf = oof.argmax(1), oof.max(1)
    v_ok = v_pred == yv

    g = threshold_ucb(v_conf, v_ok, args.max_error, alpha=args.alpha)
    policies = {
        "global_ucb": np.full(K, g),
        "class_ucb": class_thresholds_ucb(v_conf, v_pred, v_ok, K, args.max_error, args.alpha, min_n=args.min_n),
        "class_empirical_UNSAFE": class_thresholds_empirical(v_conf, v_pred, v_ok, K, args.max_error),
    }
    m = {}
    for name, thr in policies.items():
        m[name] = {"thresholds": dict(zip(classes, thr.round(2).tolist())),
                   "valid_oof": evaluate(oof, yv, thr), "test": evaluate(pt, yt, thr),
                   "test_by_year": {int(yr): {k: v for k, v in evaluate(pt[years == yr], yt[years == yr], thr).items()
                                              if k != "per_class"} for yr in sorted(set(years))}}
        # Doğrulamada sınıf başına kaç otomatik kayıt bu eşiğe dayanak oldu
        m[name]["valid_auto_n_per_class"] = {classes[c]: int(((v_pred == c) & (v_conf >= thr[c])).sum())
                                             for c in range(K)}
    res["methods"][method] = m
    if method == "isotonic":
        policy = DecisionPolicy(cal, g, meta={"method": "isotonic", "threshold_rule": "conservative_ucb (global)",
                                              "max_error": args.max_error, "model": args.model,
                                              "selected_on": "validation 2021 (5-fold OOF)",
                                              "decision": "Sena, 31 Ekim 2026: ana yöntem isotonic; "
                                                          "temperature karşılaştırma modeli"})
        policy.save(main_out / "decision_policy.joblib")
        (main_out / "decision_policy.json").write_text(json.dumps({"threshold": g, **policy.meta},
                                                                   indent=2, ensure_ascii=False))
    print(method, {n: (round(p["valid_oof"]["coverage"], 4), round(p["test"]["coverage"], 4),
                       round(p["test"]["auto_error"] or 0, 4)) for n, p in m.items()}, flush=True)

(out / "class_threshold_results.json").write_text(json.dumps(res, indent=2, ensure_ascii=False, default=float))

rows = []
for method, m in res["methods"].items():
    for name, p in m.items():
        for split in ["valid_oof", "test"]:
            for pc in p[split]["per_class"]:
                rows.append({"method": method, "policy": name, "split": split, **pc,
                             "threshold": p["thresholds"][pc["class"]]})
pd.DataFrame(rows).round(4).to_csv(out / "per_class.csv", index=False)

# Grafik: test kümesinde sınıf başına otomatik yönlendirme payı, global vs sınıf başına (isotonic)
SURFACE, INK, MUTED, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
plt.rcParams.update({"figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "axes.edgecolor": MUTED,
                     "text.color": INK, "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": MUTED,
                     "axes.grid": True, "grid.color": GRID, "axes.spines.top": False, "axes.spines.right": False})
fig, axes = plt.subplots(1, 2, figsize=(13, 4.6), sharey=True)
for ax, method in zip(axes, ["isotonic", "temperature"]):
    m = res["methods"][method]
    x = np.arange(K)
    for off, (name, col) in zip([-0.2, 0.2], [("global_ucb", "#2a78d6"), ("class_ucb", "#eb6834")]):
        vals = [pc["auto_share_of_true"] for pc in m[name]["test"]["per_class"]]
        ax.bar(x + off, vals, width=0.38, color=col, label=f"{name} (genel %{m[name]['test']['coverage'] * 100:.1f})")
    ax.set_xticks(x, classes, rotation=35, ha="right")
    ax.set_title(f"{method}: test kümesinde sınıf başına otomatik yönlendirme payı")
    ax.legend(frameon=False)
axes[0].set_ylabel("otomatik yönlendirilen pay (gerçek sınıfa göre)")
fig.tight_layout()
fig.savefig(out / "auto_share_by_class.png", dpi=130)
plt.close(fig)
