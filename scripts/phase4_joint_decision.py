"""Aşama 4: iki aşamalı sistem için uçtan uca AUTO_ROUTE / HUMAN_REVIEW kararı (ürün + sorun birlikte).

Önceden sabitlenen ayarlar (sonuçlara bakılmadan):
- Eğitim: 2017-2020 alt kümesi (data/subset_v2.parquet). Ürün modeli reports/v2/baseline/model.joblib (dondurulmuş),
  sorun modelleri Aşama 3 ile aynı ayarlarla aynı eğitim verisinde yeniden eğitilir (deterministik).
- Doğrulama: data/val2021_full.parquet (2021'in tamamı, tekrarsız, eğitim/testle çakışmasız). Rastgele ikiye bölünür
  (seed 42, ürüne göre katmanlı): VAL-A kalibratör ve meta-model, VAL-B eşik seçimi.
- Test: 2022-2025 alt kümesi; yalnızca ölçüm.
- Hedef: otomatik yönlendirilen çiftlerde ortak hata (ürün VEYA sorun yanlış) <= %5; %95 tek yönlü Clopper-Pearson
  üst sınırı, ızgaradaki tüm eşikler için Bonferroni; eşik başına en az 30 otomatik doğrulama kaydı.
  Uygun eşik yoksa yöntem hiç otomatik yönlendirme yapmaz.
- Izgaralar: tek eşik 0,005-0,995 (0,005 adım, 199 nokta); B için ürün ve sorun eşikleri 0,50-0,99 (50 x 50).
- C1 ve C2 aynı ailedir: Bonferroni 2 x 199 test üzerinden. Ana politika C ailesinden VAL-B kapsamı yüksek olandır.

Çalıştır: python scripts/phase4_joint_decision.py
Çıktı:    reports/phase4/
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
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import f1_score
from sklearn.model_selection import train_test_split

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fincomplaint.data import normalize  # noqa: E402
from fincomplaint.decision import DecisionPolicy  # noqa: E402
from fincomplaint.issues import apply_space, harmonize_issue, issue_space  # noqa: E402
from fincomplaint.joint import (IssueConfCalibrator, JointDecisionPolicy, cascade_predict,  # noqa: E402
                                clopper_pearson_interval, clopper_pearson_upper, fit_meta,
                                issue_proba_all_products, joint_predict, meta_features, select_class_thresholds,
                                select_threshold, select_two_thresholds)
from fincomplaint.metrics import expected_calibration_error  # noqa: E402
from fincomplaint.prepare import add_labels, time_split  # noqa: E402
from fincomplaint.two_stage import IssueStage  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("--data", default="data/subset_v2.parquet")
parser.add_argument("--valid", default="data/val2021_full.parquet")
parser.add_argument("--model", default="reports/v2/baseline/model.joblib")
parser.add_argument("--old-policy", default="reports/v2/decision_main/decision_policy.joblib")
parser.add_argument("--max-error", type=float, default=0.05)
parser.add_argument("--alpha", type=float, default=0.05)
parser.add_argument("--min-n", type=int, default=30)
parser.add_argument("--min-count", type=int, default=30)
parser.add_argument("--max-features", type=int, default=100_000)
parser.add_argument("--seed", type=int, default=42)
parser.add_argument("--out", default="reports/phase4")
args = parser.parse_args()

out = Path(args.out)
out.mkdir(parents=True, exist_ok=True)
t0 = time.time()
GRID = np.round(np.arange(0.005, 1.0, 0.005), 3)
GRID_B = np.round(np.arange(0.50, 1.0, 0.01), 2)


def log(*a):
    print(f"[{time.time() - t0:6.0f} sn]", *a, flush=True)


# ---------------------------------------------------------------- veri
df = add_labels(normalize(pd.read_parquet(args.data)), "v2")
df["issue_h"] = harmonize_issue(df["label"], df["issue"])
train, _old_valid, test = time_split(df, "2020-12-31", "2021-12-31")
space = issue_space(train, args.min_count)
train, test = train.copy(), test.copy().reset_index(drop=True)
for part in (train, test):
    part["issue_y"] = apply_space(part, space)

val = pd.read_parquet(args.valid)
assert val["date_received"].dt.year.eq(2021).all()
val["issue_h"] = harmonize_issue(val["label"], val["issue"])
val["issue_y"] = apply_space(val, space)
assert not set(val["complaint_id"]) & (set(train["complaint_id"]) | set(test["complaint_id"]))
va_idx, vb_idx = train_test_split(np.arange(len(val)), test_size=0.5, random_state=args.seed,
                                  stratify=val["label"])
VA, VB = val.iloc[np.sort(va_idx)].reset_index(drop=True), val.iloc[np.sort(vb_idx)].reset_index(drop=True)
res = {"settings": {**vars(args), "grid_1d": [float(GRID[0]), float(GRID[-1]), len(GRID)],
                    "grid_b": [float(GRID_B[0]), float(GRID_B[-1]), len(GRID_B)]},
       "rows": {"train": len(train), "val_full": len(val), "val_A": len(VA), "val_B": len(VB), "test": len(test)},
       "other_share": {n: float((p["issue_y"] == "Diğer").mean()) for n, p in
                       [("train", train), ("val", val), ("test", test)]}}
log(res["rows"])

# ---------------------------------------------------------------- modeller
base = joblib.load(args.model)
t = time.time()
stage = IssueStage().fit(train["text"], train["label"], train["issue_y"], max_features=args.max_features)
res["issue_stage_train_seconds"] = round(time.time() - t, 1)
log("sorun modelleri eğitildi")

# Ürün kalibrasyonu: isotonic (Sena'nın 31 Ekim kararı), yalnızca VAL-A
prod_cal = CalibratedClassifierCV(FrozenEstimator(base), method="isotonic").fit(VA["text"], VA["label"])
classes = np.asarray(prod_cal.classes_)
old_policy = DecisionPolicy.load(args.old_policy)        # Aşama 2-3 ana ürün politikası (isotonic, eşik 0,83)


def correct_pairs(part, prod, issue):
    return (part["label"].to_numpy() == np.asarray(prod)) & (part["issue_y"].to_numpy() == np.asarray(issue))


def components(part):
    pp = prod_cal.predict_proba(part["text"])
    ia = issue_proba_all_products(stage, part["text"])
    cp = cascade_predict(pp, classes, ia)
    jp = joint_predict(pp, classes, ia)
    # gerçek ürün verildiğinde sorun modelinin kendi güveni (B'nin sorun kalibratörü için)
    orc_conf = np.zeros(len(part))
    orc_pred = np.empty(len(part), dtype=object)
    for p, (cls, P) in ia.items():
        m = (part["label"] == p).to_numpy()
        orc_conf[m], orc_pred[m] = P[m].max(1), cls[P[m].argmax(1)]
    opp = old_policy.calibrated_model.predict_proba(part["text"])
    ocp = cascade_predict(opp, old_policy.calibrated_model.classes_, ia)
    return {"pp": pp, "cp": cp, "jp": jp, "orc_conf": orc_conf, "orc_pred": orc_pred, "old_cp": ocp,
            "old_auto": ocp["product_conf"].to_numpy() >= old_policy.threshold,
            "old_ok": correct_pairs(part, ocp["product"], ocp["issue"])}


C = {}
for name, part in [("VA", VA), ("VB", VB), ("test", test)]:
    C[name] = components(part)
    log(name, "tahminler hazır")


for name, part in [("VA", VA), ("VB", VB), ("test", test)]:
    c = C[name]
    c["casc_ok"] = correct_pairs(part, c["cp"]["product"], c["cp"]["issue"])
    c["joint_ok"] = correct_pairs(part, c["jp"]["product"], c["jp"]["issue"])
    c["casc_prod_ok"] = part["label"].to_numpy() == c["cp"]["product"].to_numpy()
    c["joint_prod_ok"] = part["label"].to_numpy() == c["jp"]["product"].to_numpy()

# B: sorun güveninin kendi kalibrasyonu (VAL-A, gerçek ürünle)
icals = IssueConfCalibrator().fit(VA["label"], C["VA"]["orc_conf"],
                                  C["VA"]["orc_pred"] == VA["issue_y"].to_numpy())
for name in C:
    c = C[name]
    c["issue_cal"] = icals.transform(c["cp"]["product"], c["cp"]["issue_conf_raw"].to_numpy())

# C1: çift skorunun ortak doğrulukla isotonic kalibrasyonu; C2: meta-model (VAL-A)
iso_c1 = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(C["VA"]["jp"]["joint_score"],
                                                                       C["VA"]["joint_ok"])
meta = fit_meta(meta_features(C["VA"]["pp"], classes, C["VA"]["jp"], C["VA"]["cp"]), C["VA"]["joint_ok"])
for name, part in [("VA", VA), ("VB", VB), ("test", test)]:
    c = C[name]
    c["s_A"] = c["cp"]["product_conf"].to_numpy()
    c["s_B_prod"] = c["s_A"]
    c["s_B_naive"] = c["s_A"] * c["issue_cal"]           # bağımsızlık varsayımıyla ortak güven (yalnız ölçüm)
    c["s_C1"] = iso_c1.predict(c["jp"]["joint_score"].to_numpy())
    c["s_C2"] = meta[1].predict(meta[0].predict_proba(meta_features(c["pp"], classes, c["jp"], c["cp"]))[:, 1])
log("kalibratörler hazır")

# ---------------------------------------------------------------- eşik seçimi (yalnızca VAL-B)
vb = C["VB"]


def select_all(target):
    sel = {"target": target}
    sel["A_product_only"] = select_threshold(vb["s_A"], vb["casc_ok"], target, args.alpha, GRID, args.min_n)
    sel["B_two_thresholds"] = select_two_thresholds(vb["s_B_prod"], vb["issue_cal"], vb["casc_ok"], target,
                                                    args.alpha, GRID_B, GRID_B, args.min_n)
    for m in ("C1", "C2"):
        sel[f"{m}_joint"] = select_threshold(vb[f"s_{m}"], vb["joint_ok"], target, args.alpha, GRID, args.min_n,
                                             n_tests=2 * len(GRID))
    c_main = max(("C1", "C2"), key=lambda m: (sel[f"{m}_joint"]["n_auto"], m == "C2"))
    sel["C_main"] = c_main
    sel["C_class"] = select_class_thresholds(vb[f"s_{c_main}"], vb["jp"]["product"].to_numpy(), vb["joint_ok"],
                                             list(classes), target, args.alpha, GRID, args.min_n)
    return sel


sel = select_all(args.max_error)
c_main = sel["C_main"]
res["selection_val_B"] = sel
log("eşikler:", json.dumps({k: (v["threshold"] if isinstance(v, dict) and "threshold" in v else v)
                            for k, v in sel.items() if k != "C_class"}, default=str))

# Doğrulamada ulaşılabilen en düşük ortak hata (en az 30 / 100 / 1000 otomatik kayıtla), yöntem başına
best_err = {}
for m, s_, ok_ in [("A", vb["s_A"], vb["casc_ok"]), ("naive", vb["s_B_naive"], vb["casc_ok"]),
                   ("C1", vb["s_C1"], vb["joint_ok"]), ("C2", vb["s_C2"], vb["joint_ok"])]:
    o = np.argsort(-s_, kind="stable")
    err = np.cumsum(~ok_[o]) / np.arange(1, len(o) + 1)
    best_err[m] = {f"top_{k}": float(err[k - 1]) for k in (30, 100, 1000, int(0.05 * len(o)))}
res["val_B_error_of_most_confident"] = best_err
# ---------------------------------------------------------------- politikalar
def policies(c, sel=sel):
    """Her yöntem için (tahmin ürün, tahmin sorun, güven, otomatik maskesi, doğru maskesi)."""
    c_main = sel["C_main"]
    cp, jp = c["cp"], c["jp"]
    n = len(cp)
    tB = sel["B_two_thresholds"]["threshold"]
    cls_thr = jp["product"].map({k: v["threshold"] for k, v in sel["C_class"].items()}).to_numpy(float)
    sc = c[f"s_{c_main}"]
    return {
        "A0_old_product_policy": (c["old_cp"]["product"], c["old_cp"]["issue"], c["old_cp"]["product_conf"].to_numpy(),
                                  c["old_auto"], c["old_ok"]),
        "A_product_only": (cp["product"], cp["issue"], c["s_A"], c["s_A"] >= sel["A_product_only"]["threshold"],
                           c["casc_ok"]),
        "B_two_thresholds": (cp["product"], cp["issue"], c["s_B_naive"],
                             (c["s_B_prod"] >= tB[0]) & (c["issue_cal"] >= tB[1]), c["casc_ok"]),
        "C1_joint_product": (jp["product"], jp["issue"], c["s_C1"], c["s_C1"] >= sel["C1_joint"]["threshold"],
                             c["joint_ok"]),
        "C2_joint_meta": (jp["product"], jp["issue"], c["s_C2"], c["s_C2"] >= sel["C2_joint"]["threshold"],
                          c["joint_ok"]),
        "C_class": (jp["product"], jp["issue"], sc, sc >= cls_thr, c["joint_ok"]),
        "D_all_human": (jp["product"], jp["issue"], np.zeros(n), np.zeros(n, bool), c["joint_ok"]),
    }


def evaluate(part, prod, issue, conf, auto, ok):
    prod, issue = np.asarray(prod), np.asarray(issue)
    yj = (part["label"] + " | " + part["issue_y"]).to_numpy()
    pj = np.array([f"{p} | {i}" for p, i in zip(prod, issue)])
    n, k = int(auto.sum()), int((~ok[auto]).sum())
    lo, hi = clopper_pearson_interval(k, n)
    r = {"rows": len(part), "n_auto": n, "coverage": float(auto.mean()), "expert_load": int(len(part) - n),
         "auto_joint_error": (k / n) if n else None, "auto_joint_error_ci95": [lo, hi] if n else None,
         "auto_product_error": float((part["label"].to_numpy()[auto] != prod[auto]).mean()) if n else None,
         "joint_accuracy_all": float(ok.mean()),
         "joint_macro_f1_all": float(f1_score(yj, pj, average="macro")),
         "joint_macro_f1_auto": float(f1_score(yj[auto], pj[auto], average="macro")) if n else None,
         "ece_joint": expected_calibration_error(conf, ok) if conf.any() else None,
         "brier_joint": float(((conf - ok) ** 2).mean()) if conf.any() else None}
    return r


def per_class(part, prod, auto, ok):
    rows = []
    prod = np.asarray(prod)
    for p in classes:
        m = (prod == p) & auto
        n, k = int(m.sum()), int((~ok[m]).sum())
        true_p = part["label"].to_numpy() == p
        rows.append({"product": p, "n_auto_pred": n, "errors": k, "auto_error": k / n if n else None,
                     "ucb95": clopper_pearson_upper(k, n) if n else None,
                     "auto_share_of_true_class": float(auto[true_p].mean()) if true_p.any() else None,
                     "true_class_rows": int(true_p.sum())})
    return rows


years = test["date_received"].dt.year.to_numpy()
evals, cls_rows = {}, []
for split_name, part in [("val_B", VB), ("test", test)]:
    c = C["VB" if split_name == "val_B" else "test"]
    for meth, (prod, issue, conf, auto, ok) in policies(c).items():
        e = {"all": evaluate(part, prod, issue, conf, auto, ok)}
        if split_name == "test":
            for y in sorted(set(years)):
                m = years == y
                e[int(y)] = evaluate(part[m].reset_index(drop=True), np.asarray(prod)[m],
                                     np.asarray(issue, dtype=object)[m], conf[m], auto[m],
                                     ok[m])
        evals.setdefault(meth, {})[split_name] = e
        if True:
            for r in per_class(part, prod, auto, ok):
                cls_rows.append({"split": split_name, "method": meth, **r})
res["evaluation"] = evals
pd.DataFrame(cls_rows).round(4).to_csv(out / "per_class.csv", index=False)

# Duyarlılık analizi (ana karar DEĞİL): hedef hata %5 yerine daha gevşek olsaydı her yöntem ne kadar otomasyon
# sağlardı. Eşikler yine yalnızca VAL-B'de seçilir; test yalnızca ölçülür.
sens = []
for target in (0.10, 0.15, 0.20, 0.25, 0.30):
    s_sel = select_all(target)
    pol_t = policies(C["test"], s_sel)
    pol_v = policies(vb, s_sel)
    for meth in ("A_product_only", "B_two_thresholds", "C1_joint_product", "C2_joint_meta", "C_class"):
        key = {"A_product_only": "A_product_only", "B_two_thresholds": "B_two_thresholds",
               "C1_joint_product": "C1_joint", "C2_joint_meta": "C2_joint"}.get(meth)
        row = {"target": target, "method": meth,
               "threshold": str(s_sel[key]["threshold"]) if key else
               json.dumps({k: v["threshold"] for k, v in s_sel["C_class"].items()}, default=str),
               "val_B_coverage": float(pol_v[meth][3].mean()),
               "val_B_ucb": s_sel[key]["ucb"] if key else None}
        prod, issue, conf, auto, ok = pol_t[meth]
        for y in ["all"] + sorted(set(years)):
            m = np.ones(len(test), bool) if y == "all" else years == y
            n, k = int(auto[m].sum()), int((~ok[m][auto[m]]).sum())
            row[f"test_{y}_coverage"] = float(auto[m].mean())
            row[f"test_{y}_error"] = k / n if n else None
        sens.append(row)
pd.DataFrame(sens).round(4).to_csv(out / "sensitivity_targets.csv", index=False)
res["sensitivity_targets"] = sens

# En emin olunan kayıtlarda hata türleri (VAL-B, C2 skorunun en yüksek %5'i)
top = np.argsort(-vb["s_C2"], kind="stable")[: int(0.05 * len(VB))]
wrong = top[~vb["joint_ok"][top]]
pw = vb["jp"]["product"].to_numpy()[wrong] != VB["label"].to_numpy()[wrong]
conf_pairs = pd.DataFrame({"product": VB["label"].to_numpy()[wrong][~pw],
                           "true_issue": VB["issue_y"].to_numpy()[wrong][~pw],
                           "pred_issue": vb["jp"]["issue"].to_numpy()[wrong][~pw]}).value_counts().head(10)
res["top5pct_val_B_errors"] = {"n_top": len(top), "n_wrong": len(wrong), "product_wrong": int(pw.sum()),
                               "issue_wrong_product_right": int((~pw).sum()),
                               "top_issue_confusions": [{"product": a, "true": b, "pred": c_, "n": int(n)}
                                                        for (a, b, c_), n in conf_pairs.items()]}

# Kayıt düzeyinde skorlar (metin yok; data/ altında, GitHub'a gitmez) sonraki analizler için
pd.DataFrame({"split": ["val_B"] * len(VB) + ["test"] * len(test),
              "complaint_id": np.r_[VB["complaint_id"].to_numpy(), test["complaint_id"].to_numpy()],
              "label": np.r_[VB["label"].to_numpy(), test["label"].to_numpy()],
              "issue_y": np.r_[VB["issue_y"].to_numpy(), test["issue_y"].to_numpy()],
              **{k: np.r_[vb[k], C["test"][k]] for k in ("s_A", "issue_cal", "s_B_naive", "s_C1", "s_C2",
                                                         "casc_ok", "joint_ok")},
              "cascade_product": np.r_[vb["cp"]["product"], C["test"]["cp"]["product"]],
              "cascade_issue": np.r_[vb["cp"]["issue"], C["test"]["cp"]["issue"]],
              "joint_product": np.r_[vb["jp"]["product"], C["test"]["jp"]["product"]],
              "joint_issue": np.r_[vb["jp"]["issue"], C["test"]["jp"]["issue"]]}
             ).to_parquet("data/phase4_scores.parquet", index=False)

# Kalibrasyon: kademeli ve ortak tahmin için güven türlerinin ortak doğrulukla uyumu (test ve VAL-B)
calib = {}
for split_name, key in [("val_B", "VB"), ("test", "test")]:
    c = C[key]
    calib[split_name] = {
        "product_conf_vs_product_correct": expected_calibration_error(c["s_A"], c["casc_prod_ok"]),
        "product_conf_vs_joint_correct": expected_calibration_error(c["s_A"], c["casc_ok"]),
        "naive_product_x_issue_vs_joint": expected_calibration_error(c["s_B_naive"], c["casc_ok"]),
        "C1_vs_joint": expected_calibration_error(c["s_C1"], c["joint_ok"]),
        "C2_vs_joint": expected_calibration_error(c["s_C2"], c["joint_ok"]),
        "mean_conf": {"product": float(c["s_A"].mean()), "naive": float(c["s_B_naive"].mean()),
                      "C1": float(c["s_C1"].mean()), "C2": float(c["s_C2"].mean())},
        "accuracy": {"cascade_joint": float(c["casc_ok"].mean()), "joint_decode": float(c["joint_ok"].mean()),
                     "cascade_product": float(c["casc_prod_ok"].mean()),
                     "joint_decode_product": float(c["joint_prod_ok"].mean())},
        "joint_decode_changes_product": float((c["jp"]["product"].to_numpy() != c["cp"]["product"].to_numpy()).mean()),
    }
res["calibration"] = calib

# Risk-kapsam eğrisi (VAL-B ve test) — tüm eşiklerde, rapor grafiği için
curve = []
for split_name, key in [("val_B", "VB"), ("test", "test")]:
    c = C[key]
    for meth, s, ok in [("A", c["s_A"], c["casc_ok"]), ("naive", c["s_B_naive"], c["casc_ok"]),
                        ("C1", c["s_C1"], c["joint_ok"]), ("C2", c["s_C2"], c["joint_ok"])]:
        order = np.argsort(-s)
        err = np.cumsum(~ok[order]) / np.arange(1, len(ok) + 1)
        for q in np.round(np.arange(0.01, 1.0001, 0.01), 2):
            i = max(int(q * len(ok)) - 1, 0)
            curve.append({"split": split_name, "method": meth, "coverage": q, "error": float(err[i])})
pd.DataFrame(curve).round(5).to_csv(out / "risk_coverage.csv", index=False)

# Az örnekli sınıflar: VAL-B'de C ana politikasıyla sınıf başına otomatik kayıt ve güven sınırı
small = []
for split_name, part, c in [("val_B", VB, vb), ("test", test, C["test"])]:
    for p in classes:
        m = np.where(c["jp"]["product"].to_numpy() == p)[0]
        o = m[np.argsort(-c[f"s_{c_main}"][m], kind="stable")]
        row = {"split": split_name, "product": p, "n_pred": len(m), "true_rows": int((part["label"] == p).sum())}
        for k in (30, 100, 300, 1000):
            if len(o) >= k:
                e = int((~c["joint_ok"][o[:k]]).sum())
                row[f"top{k}_error"], row[f"top{k}_ucb95"] = e / k, clopper_pearson_upper(e, k)
        small.append(row)
res["per_class_most_confident"] = small
pd.DataFrame(small).round(4).to_csv(out / "per_class_most_confident.csv", index=False)
res["support"] = {"train_by_class": train["label"].value_counts().to_dict(),
                  "val_B_by_class": VB["label"].value_counts().to_dict(),
                  "test_by_class": test["label"].value_counts().to_dict()}

# Politikayı kaydet (joblib GitHub'a gitmez; ayarlar json)
main_name = f"{c_main}_joint_{'product' if c_main == 'C1' else 'meta'}"
policy = JointDecisionPolicy(prod_cal, stage, main_name, iso_c1 if c_main == "C1" else meta,
                             sel[f"{c_main}_joint"]["threshold"],
                             meta={"max_error": args.max_error, "alpha": args.alpha, "selected_on": "val2021_full B"})
policy.save(out / "joint_policy.joblib")
(out / "joint_policy.json").write_text(json.dumps({"method": main_name, "threshold": policy.threshold,
                                                   **policy.meta}, indent=2, ensure_ascii=False))
# Kaydedilen politikanın betikteki sonuçla aynı kararı verdiğini kontrol et (testin ilk 2000 kaydı)
chk = policy.decide_clean(test["text"].iloc[:2000])
assert ((chk["decision"] == "AUTO_ROUTE").to_numpy() == policies(C["test"])[main_name][3][:2000]).all()

res["seconds_total"] = round(time.time() - t0, 1)
(out / "phase4_results.json").write_text(json.dumps(res, indent=2, ensure_ascii=False, default=float))
summary = {m: {s: {k: e[s]["all"][k] for k in ("coverage", "auto_joint_error", "joint_macro_f1_all")}
               for s in e} for m, e in evals.items()}
log(json.dumps(summary, indent=1, ensure_ascii=False, default=float))
