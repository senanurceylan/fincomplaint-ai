"""Aşama 2: kalibrasyon, eşik seçimi, AUTO_ROUTE / HUMAN_REVIEW kararı ve hata analizi.

Kurallar:
- Model Aşama 1'de eğitim yıllarıyla (2017-2020) eğitilmiş, dondurulmuş TF-IDF + Lojistik Regresyon.
- Kalibrasyon yöntemi ve güven eşiği YALNIZCA doğrulama yılında (2021) seçilir.
  Doğrulama içinde 5 katlı çapraz (out-of-fold) olasılık kullanılır.
- Seçim kuralı önceden sabit: en düşük doğrulama Brier skoru olan yöntem; eşik hata <= %5 hedefiyle.
- Test (2022-2025) yalnızca seçilenleri ölçmek için kullanılır.

Çalıştır: python scripts/phase2_calibration.py
Çıktı:    reports/phase2/ (json, csv, png) ve reports/phase2/decision_policy.joblib (GitHub'a gitmez)
"""
import argparse
import json
import sys
import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fincomplaint.calibration import (METHODS, brier_score, fit_calibrator, log_loss,  # noqa: E402
                                      out_of_fold_proba, reliability_bins)
from fincomplaint.data import normalize  # noqa: E402
from fincomplaint.decision import AUTO_ROUTE, DecisionPolicy  # noqa: E402
from fincomplaint.inference import load_model  # noqa: E402
from fincomplaint.metrics import (expected_calibration_error, threshold_ucb,  # noqa: E402
                                  threshold_for_error)
from fincomplaint.prepare import add_labels, time_split  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("--data", default="data/subset_v2.parquet")
parser.add_argument("--label-version", default="v2", choices=["v1", "v2"])
parser.add_argument("--model", default="reports/v2/baseline/model.joblib")
parser.add_argument("--train-end", default="2020-12-31")
parser.add_argument("--valid-end", default="2021-12-31")
parser.add_argument("--max-error", type=float, default=0.05)
parser.add_argument("--seed", type=int, default=42)
# brier: Aşama 2 v1 kuralı (en düşük doğrulama Brier).
# gated: veri v2 öncesinde tanımlanan kural (aşağıda select_gated), adaylar isotonic ve temperature.
parser.add_argument("--selection", default="gated", choices=["brier", "gated"])
parser.add_argument("--candidates", default="isotonic,temperature")
parser.add_argument("--max-recall-drop", type=float, default=0.05)
parser.add_argument("--max-macro-f1-drop", type=float, default=0.005)
parser.add_argument("--out", default="reports/v2/phase2")
args = parser.parse_args()

out = Path(args.out)
out.mkdir(parents=True, exist_ok=True)
t0 = time.time()

df = add_labels(normalize(pd.read_parquet(args.data)), args.label_version)
_, valid, test = time_split(df, args.train_end, args.valid_end)
model = load_model(args.model)
classes = np.asarray(model.classes_)
idx = {c: i for i, c in enumerate(classes)}
yv, yt = valid["label"].map(idx).to_numpy(), test["label"].map(idx).to_numpy()
test_year = test["date_received"].dt.year.to_numpy()


def summarize(proba, y):
    pred, conf = proba.argmax(1), proba.max(1)
    ok = pred == y
    return {"accuracy": float(ok.mean()),
            "macro_f1": float(f1_score(y, pred, average="macro", labels=range(len(classes)))),
            "nll": log_loss(proba, y), "brier": brier_score(proba, y),
            "ece": expected_calibration_error(conf, ok), "mean_confidence": float(conf.mean())}


def selective(proba, y, thr):
    pred, conf = proba.argmax(1), proba.max(1)
    auto = conf >= thr
    r = {"threshold": float(thr), "n": int(len(y)), "coverage": float(auto.mean()),
         "human_review": float(1 - auto.mean())}
    if auto.any():
        r["selective_accuracy"] = float((pred[auto] == y[auto]).mean())
        r["selective_error"] = 1 - r["selective_accuracy"]
        r["selective_macro_f1"] = float(f1_score(y[auto], pred[auto], average="macro",
                                                 labels=sorted(set(y[auto]) | set(pred[auto]))))
    else:
        r.update(selective_accuracy=None, selective_error=None, selective_macro_f1=None)
    return r


# 1-3. Olasılıklar ve kalibrasyon yöntemleri
RULES = {
    "brier": "yöntem: en düşük doğrulama (OOF) Brier; eşik: doğrulama OOF güveniyle hata <= max_error",
    "gated": ("adaylar arasında, yalnızca 2021 doğrulama OOF ile: (1) hiçbir sınıfın recall'u kalibrasyonsuz modele göre "
              "max_recall_drop'tan fazla düşmemeli, (2) macro-F1 kalibrasyonsuzdan max_macro_f1_drop'tan fazla düşmemeli; "
              "geçenlerden temkinli eşikte en yüksek doğrulama kapsamı seçilir, kapsam farkı < 0,01 ise düşük Brier; "
              "hiçbiri geçmezse kalibrasyonsuz model"),
}
res = {"rule": RULES[args.selection], "selection": args.selection,
       "max_error": args.max_error, "seed": args.seed, "valid_rows": len(valid), "test_rows": len(test),
       "methods": {}}
oof, test_proba = {}, {}
for m in METHODS:
    t = time.time()
    oof[m] = out_of_fold_proba(model, valid["text"], valid["label"], m, seed=args.seed)
    cal = fit_calibrator(model, valid["text"].to_numpy(), valid["label"].to_numpy(), m)
    test_proba[m] = cal.predict_proba(test["text"])
    res["methods"][m] = {"valid_oof": summarize(oof[m], yv), "test": summarize(test_proba[m], yt),
                         "test_by_year": {int(yr): summarize(test_proba[m][test_year == yr], yt[test_year == yr])
                                          for yr in sorted(set(test_year))},
                         "seconds": round(time.time() - t, 1)}
    if m != "none":
        res["methods"][m]["calibrator"] = cal
    print(m, json.dumps({k: round(v, 4) for k, v in res["methods"][m]["valid_oof"].items()}), flush=True)

# Duyarlılık: her yöntemde doğrulamada seçilen deneysel eşik ve onun testteki karşılığı (yalnızca rapor için)
for m in METHODS:
    c, ok = oof[m].max(1), oof[m].argmax(1) == yv
    thr = threshold_for_error(c, ok, args.max_error)
    res["methods"][m]["sensitivity_empirical_threshold"] = {
        "threshold": thr, "valid_oof": selective(oof[m], yv, thr), "test": selective(test_proba[m], yt, thr)}

def class_recall(proba, y):
    pred = proba.argmax(1)
    return {c: float((pred[y == i] == i).mean()) for i, c in enumerate(classes)}


# Her yöntem için temkinli eşik ve kapı ölçütleri (yalnızca doğrulama OOF)
base_recall = class_recall(oof["none"], yv)
for m in METHODS:
    c, ok = oof[m].max(1), oof[m].argmax(1) == yv
    thr = threshold_ucb(c, ok, args.max_error)
    rec = class_recall(oof[m], yv)
    drop = {k: base_recall[k] - rec[k] for k in rec}
    res["methods"][m]["conservative"] = {
        "threshold": thr, "valid_oof": selective(oof[m], yv, thr), "test": selective(test_proba[m], yt, thr),
        "test_by_year": {int(yr): selective(test_proba[m][test_year == yr], yt[test_year == yr], thr)
                         for yr in sorted(set(test_year))}}
    res["methods"][m]["valid_oof_class_recall"] = rec
    res["methods"][m]["test_class_recall"] = class_recall(test_proba[m], yt)
    res["methods"][m]["gate"] = {
        "max_recall_drop": max(drop.values()), "worst_class": max(drop, key=drop.get),
        "macro_f1_drop": res["methods"]["none"]["valid_oof"]["macro_f1"] - res["methods"][m]["valid_oof"]["macro_f1"]}
    g = res["methods"][m]["gate"]
    g["passed"] = bool(g["max_recall_drop"] <= args.max_recall_drop and g["macro_f1_drop"] <= args.max_macro_f1_drop)


def select_gated(candidates):
    ok = [m for m in candidates if res["methods"][m]["gate"]["passed"]]
    if not ok:
        return "none"
    cov = {m: res["methods"][m]["conservative"]["valid_oof"]["coverage"] for m in ok}
    top = max(cov.values())
    near = [m for m in ok if top - cov[m] < 0.01]
    return min(near, key=lambda m: res["methods"][m]["valid_oof"]["brier"])


if args.selection == "brier":
    best = min(METHODS, key=lambda m: res["methods"][m]["valid_oof"]["brier"])
else:
    res["candidates"] = args.candidates.split(",")
    best = select_gated(res["candidates"])
res["selected_method"] = best
calibrator = res["methods"][best].pop("calibrator", None) or fit_calibrator(model, None, None, "none")
for m in METHODS:
    res["methods"][m].pop("calibrator", None)

# 4. Eşik: yalnızca doğrulama OOF olasılıklarıyla
v_conf, v_ok = oof[best].max(1), oof[best].argmax(1) == yv
thresholds = {
    "empirical": threshold_for_error(v_conf, v_ok, args.max_error),
    "conservative_ucb": threshold_ucb(v_conf, v_ok, args.max_error),
}
res["thresholds"] = thresholds
policy_name = "conservative_ucb"
policy = DecisionPolicy(calibrator, thresholds[policy_name],
                        meta={"method": best, "threshold_rule": policy_name, "max_error": args.max_error,
                              "model": args.model, "selected_on": "validation 2021 (5-fold OOF)"})
policy.save(out / "decision_policy.joblib")

# 5. Eşik tablosu (doğrulama: seçim için; test: yalnızca ölçüm)
grid = [0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.95, 0.97, 0.99]
rows = []
for name, thr in [*((f"{t:.2f}", t) for t in grid), *thresholds.items()]:
    for split, proba, y in [("valid_oof", oof[best], yv), ("test", test_proba[best], yt)]:
        rows.append({"threshold_name": name, "split": split, **selective(proba, y, thr)})
table = pd.DataFrame(rows)
table.round(4).to_csv(out / "threshold_table.csv", index=False)
res["threshold_table"] = rows

# 6-7. Karar modülünü testte çalıştır, yıl bazında raporla
dec = policy.decide_proba(test_proba[best])
assert np.allclose(dec["confidence"], test_proba[best].max(1))
res["decision_test"] = {name: {"all": selective(test_proba[best], yt, thr),
                               **{int(yr): selective(test_proba[best][test_year == yr], yt[test_year == yr], thr)
                                  for yr in sorted(set(test_year))}}
                        for name, thr in thresholds.items()}
res["decision_counts_test"] = dec["decision"].value_counts().to_dict()

# 8. Sınıf bazlı karar sonuçları ve zayıf sınıfların hata analizi
pred = test_proba[best].argmax(1)
auto = (dec["decision"] == AUTO_ROUTE).to_numpy()
per_class = []
for i, c in enumerate(classes):
    true_c, pred_c = yt == i, pred == i
    per_class.append({
        "class": c, "test_support": int(true_c.sum()),
        "recall_all": float((pred[true_c] == i).mean()),
        "precision_all": float((yt[pred_c] == i).mean()) if pred_c.any() else None,
        "auto_share_of_true": float(auto[true_c].mean()),
        "auto_precision": float((yt[pred_c & auto] == i).mean()) if (pred_c & auto).any() else None,
        "auto_predicted": int((pred_c & auto).sum()),
        "valid_support": int((yv == i).sum()),
    })
pd.DataFrame(per_class).round(4).to_csv(out / "per_class_decision.csv", index=False)
res["per_class_decision"] = per_class

cm = pd.DataFrame(confusion_matrix(yt, pred), index=classes, columns=classes)
cm.to_csv(out / "confusion_test.csv")
lr = model.named_steps["logisticregression"]
vocab = np.asarray(model.named_steps["tfidfvectorizer"].get_feature_names_out())
focus = {}
for c in ["Bireysel kredi", "Taşıt kredisi"]:
    i = idx[c]
    part = test.assign(pred=classes[pred], conf=test_proba[best].max(1), auto=auto)
    true_c = part[part["label"] == c]
    wrong = true_c[true_c["pred"] != c]
    fp = part[(part["pred"] == c) & (part["label"] != c)]
    focus[c] = {
        "test_support": len(true_c),
        "recall": float((true_c["pred"] == c).mean()),
        "missed_to": wrong["pred"].value_counts().to_dict(),
        "false_positive_from": fp["label"].value_counts().to_dict(),
        "recall_by_sub_product": true_c.groupby("sub_product")
                                       .apply(lambda g: {"n": len(g), "recall": round(float((g["pred"] == c).mean()), 3)},
                                              include_groups=False).to_dict(),
        "errors_by_issue_top": wrong["issue"].value_counts().head(8).to_dict(),
        "share_sent_to_human_review": float(1 - true_c["auto"].mean()),
        "auto_routed_errors": int((wrong["auto"]).sum()),
        "train_support": int(((df["label"] == c) & (df["date_received"] <= args.train_end)).sum()),
        "sub_product_share_train": df[(df["label"] == c) & (df["date_received"] <= args.train_end)]
                                   ["sub_product"].value_counts(normalize=True).round(3).to_dict(),
        "sub_product_share_test": true_c["sub_product"].value_counts(normalize=True).round(3).to_dict(),
        "top_features": vocab[np.argsort(-lr.coef_[i])[:15]].tolist(),
    }
res["focus_classes"] = focus

# Grafikler
SURFACE, INK, MUTED, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#6250d6"]
plt.rcParams.update({"figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "axes.edgecolor": MUTED,
                     "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": MUTED, "text.color": INK,
                     "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "font.size": 10,
                     "axes.spines.top": False, "axes.spines.right": False})

fig, axes = plt.subplots(1, len(METHODS), figsize=(16, 4.2), sharey=True)
for ax, m in zip(axes, METHODS):
    for label, proba, y, col in [("doğrulama (OOF)", oof[m], yv, SERIES[0]), ("test", test_proba[m], yt, SERIES[1])]:
        b = reliability_bins(proba.max(1), proba.argmax(1) == y)
        ax.plot([x["confidence"] for x in b], [x["accuracy"] for x in b], "-o", color=col, lw=2, ms=4, label=label)
    ax.plot([0, 1], [0, 1], "--", color=MUTED, lw=1)
    v = res["methods"][m]
    ax.set_title(f"{m}\nECE doğr. {v['valid_oof']['ece']:.3f} · test {v['test']['ece']:.3f}", fontsize=10)
    ax.set_xlabel("ortalama güven")
    ax.set_xlim(0.2, 1)
    ax.set_ylim(0.2, 1)
axes[0].set_ylabel("gerçek doğruluk")
axes[0].legend(frameon=False, loc="upper left")
fig.suptitle("Güvenilirlik diyagramı (en yüksek sınıf olasılığı, 15 aralık)")
fig.tight_layout()
fig.savefig(out / "reliability_diagrams.png", dpi=130)
plt.close(fig)

fig, ax = plt.subplots(figsize=(7, 4.5))
curves = [("doğrulama 2021 (OOF)", oof[best], yv)] + [
    (f"test {yr}", test_proba[best][test_year == yr], yt[test_year == yr]) for yr in sorted(set(test_year))]
for (label, proba, y), col in zip(curves, SERIES):
    conf, ok = proba.max(1), proba.argmax(1) == y
    order = np.argsort(-conf)
    cov = np.arange(1, len(ok) + 1) / len(ok)
    err = np.cumsum(~ok[order]) / np.arange(1, len(ok) + 1)
    ax.plot(cov, err, color=col, lw=2, label=label)
ax.axhline(args.max_error, color=MUTED, ls="--", lw=1)
ax.text(0.01, args.max_error + 0.004, f"hedef hata %{args.max_error * 100:.0f}", color=MUTED, fontsize=9)
ax.set_xlabel("kapsam (otomatik yönlendirilen pay)")
ax.set_ylabel("otomatik kısımdaki hata")
ax.set_title(f"Risk-kapsam eğrisi ({best} kalibrasyonu)")
ax.legend(frameon=False)
fig.tight_layout()
fig.savefig(out / "risk_coverage.png", dpi=130)
plt.close(fig)

fig, ax = plt.subplots(figsize=(7, 4.5))
grid_t = np.round(np.arange(0.30, 1.0, 0.01), 2)
for (label, proba, y), col in zip(curves, SERIES):
    ax.plot(grid_t, [(proba.max(1) >= t).mean() for t in grid_t], color=col, lw=2, label=label)
for name, thr in thresholds.items():
    left = name == "empirical"
    ax.axvline(thr, color=MUTED, ls=":" if left else "--", lw=1)
    ax.text(thr, 0.9 if left else 0.75, f"{name} {thr:.2f} " if left else f" {name} {thr:.2f}",
            color=MUTED, fontsize=8, ha="right" if left else "left")
ax.set_xlabel("güven eşiği")
ax.set_ylabel("kapsam")
ax.set_title("Eşiğe göre otomatik yönlendirme kapsamı")
ax.legend(frameon=False)
fig.tight_layout()
fig.savefig(out / "coverage_by_threshold.png", dpi=130)
plt.close(fig)

res["seconds_total"] = round(time.time() - t0, 1)
(out / "phase2_results.json").write_text(json.dumps(res, indent=2, ensure_ascii=False, default=float))
(out / "decision_policy.json").write_text(json.dumps({"threshold": policy.threshold, **policy.meta},
                                                      indent=2, ensure_ascii=False))
print(json.dumps({k: res[k] for k in ["selected_method", "thresholds", "decision_counts_test"]}, indent=2))
print(table[table["threshold_name"].isin(list(thresholds))].round(4).to_string())
print(f"toplam {res['seconds_total']} sn")
