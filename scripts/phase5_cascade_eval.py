"""Aşama 5 değerlendirmesi: kademeli insan denetimli tasarım.

Tasarım: ürün güveni eşiği geçerse şikâyet YALNIZCA ürün kuyruğuna otomatik atanır; geçmezse ürünü uzman belirler.
Sorun hiçbir zaman otomatik atanmaz: model Top-3 öneri sunar, nihai sorunu uzman seçer.

Bu betik yöntem veya eşik SEÇMEZ. Ölçülenler:
1. Baseline ürün politikası (Aşama 2-3: isotonic, eşik 0,83; models/product_policy.joblib):
   ürün kuyruğu otomasyonu ve ürün hatası. Bu ürün otomasyonudur, ürün + sorun çifti otomasyonu DEĞİLDİR.
2. Sorun önerileri: Top-1 ve Top-3 isabet, iki senaryoda ayrı ayrı:
   a) doğru ürün verildiğinde (uzman ürünü doğru belirlemiş/düzeltmiş),
   b) tahmin edilen ürünle (model ürünü; ürün yanlışsa öneriler de yanlış ürünün sorunlarından gelir).
   Ayrıca otomatik atanan ve uzmana giden kayıtlar ayrı raporlanır.
3. Ayrı deney (backend'de varsayılan DEĞİL): ürün kalibratörünün genişletilmiş 2021 verisinde yeniden öğrenilmesi.
   VAL-A'da isotonic, VAL-B'de Aşama 2 ile aynı kuralla (ürün hatası %5, Clopper-Pearson %95, Bonferroni 99 eşik)
   eşik seçimi; test yalnızca ölçüm. Baseline ile yan yana raporlanır.

Çalıştır: python scripts/phase5_cascade_eval.py   (önce: python scripts/export_models.py)
Çıktı:    reports/phase5/
"""
import argparse
import json
import sys
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.frozen import FrozenEstimator
from sklearn.model_selection import train_test_split

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fincomplaint.api.engine import load_engine  # noqa: E402
from fincomplaint.data import normalize  # noqa: E402
from fincomplaint.issues import apply_space, harmonize_issue, issue_space  # noqa: E402
from fincomplaint.joint import clopper_pearson_interval  # noqa: E402
from fincomplaint.metrics import threshold_ucb  # noqa: E402
from fincomplaint.prepare import add_labels, time_split  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("--data", default="data/subset_v2.parquet")
parser.add_argument("--valid", default="data/val2021_full.parquet")
parser.add_argument("--models", default="models")
parser.add_argument("--base-model", default="reports/v2/baseline/model.joblib")
parser.add_argument("--seed", type=int, default=42)
parser.add_argument("--out", default="reports/phase5")
args = parser.parse_args()
out = Path(args.out)
out.mkdir(parents=True, exist_ok=True)
t0 = time.time()


def log(*a):
    print(f"[{time.time() - t0:6.0f} sn]", *a, flush=True)


engine = load_engine(args.models)            # SHA256 doğrulamalı yükleme (backend ile aynı yol)
policy, stage = engine.product_policy, engine.issue_stage

df = add_labels(normalize(pd.read_parquet(args.data)), "v2")
df["issue_h"] = harmonize_issue(df["label"], df["issue"])
train, old_valid, test = time_split(df, "2020-12-31", "2021-12-31")
space = issue_space(train, 30)
test = test.copy().reset_index(drop=True)
test["issue_y"] = apply_space(test, space)
val = pd.read_parquet(args.valid)
val["issue_h"] = harmonize_issue(val["label"], val["issue"])
val["issue_y"] = apply_space(val, space)
va_idx, vb_idx = train_test_split(np.arange(len(val)), test_size=0.5, random_state=args.seed, stratify=val["label"])
VA, VB = val.iloc[np.sort(va_idx)].reset_index(drop=True), val.iloc[np.sort(vb_idx)].reset_index(drop=True)
# Baseline kalibratörü eski 11 bin kayıtlık 2021 örnekleminde öğrenildi; adil karşılaştırma için VAL-B'den çıkarılır.
VB = VB[~VB["complaint_id"].isin(set(old_valid["complaint_id"]))].reset_index(drop=True)
res = {"rows": {"val_B_without_old_subset": len(VB), "val_A": len(VA), "test": len(test)},
       "note": "Ürün otomasyonu ürün kuyruğuna atamadır; sorun her zaman uzman tarafından belirlenir."}
log(res["rows"])


def topk_given(texts, products, k=3):
    """Verilen ürünün sorun modelinden ilk k öneri (olasılık sırasıyla)."""
    texts, products = pd.Series(list(texts)), np.asarray(products)
    out_ = np.empty((len(texts), k), dtype=object)
    out_[:] = None
    for p, model in stage.models.items():
        m = products == p
        if m.any():
            P = model.predict_proba(texts[m])
            order = np.argsort(-P, 1)[:, :k]
            cls = np.asarray(model.classes_)
            top = cls[order]
            if top.shape[1] < k:
                top = np.hstack([top, np.full((len(top), k - top.shape[1]), None, dtype=object)])
            out_[m] = top
    return out_


def hits(top, truth):
    truth = np.asarray(truth)[:, None]
    return (top[:, :1] == truth).any(1), (top == truth).any(1)


def summarise(part, mask_auto, prod_pred, tk_true, tk_pred):
    yp = part["label"].to_numpy()
    prod_ok = prod_pred == yp
    t1_true, t3_true = hits(tk_true, part["issue_y"])
    t1_pred, t3_pred = hits(tk_pred, part["issue_y"])
    # tahmin edilen ürün senaryosunda isabet, ürünün de doğru olmasını gerektirir (yanlış ürünün sorunu sayılmaz)
    t1_pred, t3_pred = t1_pred & prod_ok, t3_pred & prod_ok
    n_auto = int(mask_auto.sum())
    lo, hi = clopper_pearson_interval(int((~prod_ok[mask_auto]).sum()), n_auto)
    r = {"rows": len(part), "product_queue_auto": n_auto, "product_queue_auto_share": float(mask_auto.mean()),
         "product_error_in_auto": float((~prod_ok[mask_auto]).mean()) if n_auto else None,
         "product_error_in_auto_ci95": [lo, hi] if n_auto else None,
         "product_review_load": int(len(part) - n_auto), "issue_review_load": len(part),
         "product_accuracy_all": float(prod_ok.mean())}
    for name, m in [("all", np.ones(len(part), bool)), ("auto", mask_auto), ("human", ~mask_auto)]:
        if m.any():
            r[f"issue_{name}"] = {
                "rows": int(m.sum()),
                "true_product_top1": float(t1_true[m].mean()), "true_product_top3": float(t3_true[m].mean()),
                "pred_product_top1": float(t1_pred[m].mean()), "pred_product_top3": float(t3_pred[m].mean())}
    return r, t1_true, t3_true


# ---------------------------------------------------------------- 1-2: baseline politika + Top-k
evals, per_prod = {}, []
store = {}
for name, part in [("val_B", VB), ("test", test)]:
    proba = policy.calibrated_model.predict_proba(part["text"])
    prod_pred = np.asarray(policy.calibrated_model.classes_)[proba.argmax(1)]
    auto = proba.max(1) >= policy.threshold
    tk_true = topk_given(part["text"], part["label"])
    tk_pred = topk_given(part["text"], prod_pred)
    store[name] = (proba, prod_pred, auto, tk_true, tk_pred)
    e = {"all": summarise(part, auto, prod_pred, tk_true, tk_pred)[0]}
    if name == "test":
        yrs = part["date_received"].dt.year.to_numpy()
        for y in sorted(set(yrs)):
            m = yrs == y
            e[int(y)] = summarise(part[m].reset_index(drop=True), auto[m], prod_pred[m], tk_true[m], tk_pred[m])[0]
        _, t1, t3 = summarise(part, auto, prod_pred, tk_true, tk_pred)
        for p, g in part.assign(t1=t1, t3=t3).groupby("label"):
            per_prod.append({"product": p, "rows": len(g), "issue_classes": len(space.get(p, ())) + 1,
                             "true_product_top1": g["t1"].mean(), "true_product_top3": g["t3"].mean()})
    evals[name] = e
    log(name, "değerlendirildi")
res["baseline_policy"] = {"threshold": policy.threshold, "method": "isotonic (Aşama 2-3)", "evaluation": evals}
pd.DataFrame(per_prod).round(4).to_csv(out / "issue_topk_by_product_test.csv", index=False)

# ---------------------------------------------------------------- 3: ayrı deney, genişletilmiş 2021 ile yeniden kalibrasyon
base = joblib.load(args.base_model)
recal = CalibratedClassifierCV(FrozenEstimator(base), method="isotonic").fit(VA["text"], VA["label"])
pb = recal.predict_proba(VB["text"])
correct_b = np.asarray(recal.classes_)[pb.argmax(1)] == VB["label"].to_numpy()
thr = threshold_ucb(pb.max(1), correct_b, 0.05, alpha=0.05, min_n=30)
exp = {"rule": "ürün hatası %95 üst sınırı <= %5, Bonferroni 99 eşik, en az 30 kayıt (Aşama 2 kuralı)",
       "fit_on": f"VAL-A ({len(VA)})", "threshold_selected_on": f"VAL-B eski alt küme hariç ({len(VB)})",
       "threshold": thr, "results": {}}
for name, part in [("val_B", VB), ("test", test)]:
    rows = {}
    pr = recal.predict_proba(part["text"])
    variants = {"baseline_0.83": store[name][0], "recalibrated": pr}
    yrs = part["date_received"].dt.year.to_numpy() if name == "test" else np.zeros(len(part), int)
    for vname, P in variants.items():
        t = policy.threshold if vname.startswith("baseline") else thr
        pred = np.asarray(policy.calibrated_model.classes_ if vname.startswith("baseline") else recal.classes_)[P.argmax(1)]
        auto = P.max(1) >= t
        ok = pred == part["label"].to_numpy()
        rr = {}
        for y in (["all"] + sorted(set(yrs)) if name == "test" else ["all"]):
            m = np.ones(len(part), bool) if y == "all" else yrs == y
            n, k = int(auto[m].sum()), int((~ok[m & auto]).sum())
            rr[str(y)] = {"coverage": float(auto[m].mean()), "n_auto": n, "product_error": k / n if n else None,
                          "ci95": clopper_pearson_interval(k, n) if n else None}
        rows[vname] = rr
    exp["results"][name] = rows
res["experiment_recalibration_val2021_full"] = exp
log("yeniden kalibrasyon eşiği", thr)

res["seconds"] = round(time.time() - t0, 1)
(out / "phase5_eval.json").write_text(json.dumps(res, indent=2, ensure_ascii=False, default=float))
log(json.dumps({k: v["all"] for k, v in evals.items()}, indent=1, ensure_ascii=False, default=float))
log(json.dumps(exp["results"], indent=1, default=float))
