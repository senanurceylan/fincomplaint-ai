"""Yeniden üretilen model sürümünün doğrulaması (Aşama 6 sonrası, 2026-12).

Modeller değiştirilmez, raporlar değiştirilmez. Bu betik yalnızca okur ve karşılaştırır:

A. Yapı ve köken
   - backend'in kendi güvenli yükleme yolu (load_engine): MANIFEST.json + SHA256
   - veri sürümü (subset_v2 SHA256), kütüphane sürümleri (requirements-lock.txt)
   - eğitim parametreleri (TF-IDF + LR ve sorun modelleri), sınıf sırası, kalibrasyon yöntemi ve 0,83 eşiği
   - ürün politikasının içindeki taban modelin reports/v2/baseline/model.joblib ile aynı olması
B. Davranış: test (2022-2025) üzerinde yeniden hesaplanan sayıların depodaki Aşama 1-5 raporlarıyla karşılaştırılması
   - taban model: accuracy, macro-F1, ECE (reports/v2/baseline/metrics.json)
   - isotonic ürün politikası: accuracy, macro-F1, ECE, Brier (reports/v2/phase2/phase2_results.json)
   - 0,83'te otomatik kapsam ve otomatik kısımdaki ürün hatası, yıllara göre (reports/phase5/phase5_eval.json)
   - Top-1/Top-3 sorun isabeti: doğru ürünle ve tahmin edilen ürünle (reports/phase5/phase5_eval.json)
C. İsteğe bağlı (--regenerated DIR): betiklerin yeniden ürettiği rapor JSON'larının depodakilerle derin karşılaştırması.
   Yalnızca süre, Python sürümü ve model dosyası SHA'sı alanlarındaki farklara izin verilir.

Çalıştır: python scripts/verify_model_release.py --models models --out reports/model_release/verification.json
Çıkış kodu 0 = bütün denetimler geçti.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import scipy
import sklearn
from sklearn.metrics import accuracy_score, f1_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fincomplaint.api.engine import load_engine  # noqa: E402
from fincomplaint.calibration import brier_score  # noqa: E402
from fincomplaint.data import normalize  # noqa: E402
from fincomplaint.issues import apply_space, harmonize_issue, issue_space  # noqa: E402
from fincomplaint.metrics import expected_calibration_error  # noqa: E402
from fincomplaint.prepare import add_labels, time_split  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("--models", default="models")
parser.add_argument("--data", default="data/subset_v2.parquet")
parser.add_argument("--base-model", default="reports/v2/baseline/model.joblib")
parser.add_argument("--regenerated", default=None, help="betiklerin yeniden ürettiği reports/ kopyası (isteğe bağlı)")
parser.add_argument("--out", default="reports/model_release/verification.json")
args = parser.parse_args()

EXPECTED_DATA_SHA = "19ecbf9d864283430cca7b9df8d977849386ea3772d9d8a4e6420810e33f1c46"   # DATA.md, veri v2
THRESHOLD, METHOD = 0.83, "isotonic"
BASE_TFIDF = dict(ngram_range=(1, 2), min_df=3, max_features=200_000, sublinear_tf=True)    # train_baseline.py
BASE_LR = dict(max_iter=2000, C=4.0, class_weight="balanced")
ISSUE_TFIDF = dict(ngram_range=(1, 2), min_df=2, max_features=100_000, sublinear_tf=True)   # two_stage.py
ISSUE_MIN_COUNT = 30
TOL = 1e-12            # sayılar birebir aynı olmalı; yalnızca kayan nokta gösterim payı

checks: list[dict] = []


def check(name: str, ok: bool, expected=None, actual=None, note: str | None = None) -> bool:
    checks.append({"check": name, "ok": bool(ok), "expected": expected, "actual": actual, **({"note": note} if note else {})})
    print(("OK   " if ok else "FAIL ") + name + ("" if ok else f"  beklenen={expected} bulunan={actual}"))
    return ok


def close(name, expected, actual):
    return check(name, abs(float(expected) - float(actual)) <= TOL, expected, actual)


def sha256(path) -> str:
    d = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            d.update(chunk)
    return d.hexdigest()


def jload(rel):
    return json.loads((ROOT / rel).read_text())


# ------------------------------------------------------------------ A. yapı ve köken
engine = load_engine(args.models)                  # SHA256 doğrulaması burada; uyuşmazsa ModelIntegrityError
manifest = engine.manifest
check("backend güvenli yükleme (MANIFEST + SHA256)", True, actual=engine.version)
for name, digest in manifest["files"].items():
    check(f"MANIFEST SHA256 = dosya SHA256: {name}", sha256(Path(args.models) / name) == digest, digest, None)

check("veri sürümü (MANIFEST): subset_v2 SHA256", manifest["data_sha256"]["subset_v2.parquet"] == EXPECTED_DATA_SHA,
      EXPECTED_DATA_SHA, manifest["data_sha256"]["subset_v2.parquet"])
if Path(args.data).is_file():
    check("veri sürümü (yerel dosya): subset_v2 SHA256", sha256(args.data) == EXPECTED_DATA_SHA,
          EXPECTED_DATA_SHA, sha256(args.data))

lock = dict(re.findall(r"^([A-Za-z0-9_.-]+)==(\S+)", (ROOT / "requirements-lock.txt").read_text(), re.M))
check("scikit-learn sürümü (MANIFEST = lock)", manifest["sklearn_version"] == lock["scikit-learn"],
      lock["scikit-learn"], manifest["sklearn_version"])
for mod, key in ((sklearn, "scikit-learn"), (np, "numpy"), (pd, "pandas"), (scipy, "scipy")):
    check(f"çalışan {key} sürümü = lock", mod.__version__ == lock[key], lock[key], mod.__version__)
check("Python sürümü (bilgi)", True, actual=manifest.get("python"),
      note="önceki üretim 3.13.17; lock dosyası Python yama sürümünü sabitlemiyor")

policy = engine.product_policy
cal = policy.calibrated_model
check("kalibrasyon yöntemi", getattr(cal, "method", None) == METHOD and policy.meta.get("method") == METHOD,
      METHOD, [getattr(cal, "method", None), policy.meta.get("method")])
check("karar eşiği", policy.threshold == THRESHOLD and manifest["product_policy"]["threshold"] == THRESHOLD,
      THRESHOLD, policy.threshold)
check("eşik kuralı", policy.meta.get("threshold_rule") == "conservative_ucb (global)",
      "conservative_ucb (global)", policy.meta.get("threshold_rule"))
check("%5 hedefi yalnızca ürün için", manifest["product_policy"]["target_refers_to"] == "yalnızca ürün hatası",
      "yalnızca ürün hatası", manifest["product_policy"]["target_refers_to"])

base_metrics = jload("reports/v2/baseline/metrics.json")["time_split"]
report_classes = list(base_metrics["confusion"].keys())
check("ürün sınıf sırası = raporlardaki sıra", engine.products == report_classes, report_classes, engine.products)
check("ürün sınıf sırası = MANIFEST", engine.products == manifest["product_policy"]["classes"],
      manifest["product_policy"]["classes"], engine.products)
for i, cc in enumerate(cal.calibrated_classifiers_):
    check(f"kalibratör {i}: sınıf sırası", [str(c) for c in cc.classes] == engine.products, engine.products,
          [str(c) for c in cc.classes])

# kalibrasyonun içindeki dondurulmuş taban model
inner = cal.estimator.estimator if hasattr(cal.estimator, "estimator") else cal.estimator
vec, lr = inner.steps[0][1], inner.steps[-1][1]
check("taban TF-IDF parametreleri", all(vec.get_params()[k] == v for k, v in BASE_TFIDF.items()),
      BASE_TFIDF, {k: vec.get_params()[k] for k in BASE_TFIDF})
check("taban LR parametreleri", all(lr.get_params()[k] == v for k, v in BASE_LR.items()),
      BASE_LR, {k: lr.get_params()[k] for k in BASE_LR})


def fingerprint(pipe) -> dict:
    v, m = pipe.steps[0][1], pipe.steps[-1][1]
    voc = json.dumps(sorted((k, int(i)) for k, i in v.vocabulary_.items()), ensure_ascii=False).encode()
    h = lambda b: hashlib.sha256(b).hexdigest()  # noqa: E731
    return {"vocabulary_size": len(v.vocabulary_), "vocabulary_sha256": h(voc), "idf_sha256": h(v.idf_.tobytes()),
            "coef_sha256": h(m.coef_.tobytes()), "intercept_sha256": h(m.intercept_.tobytes()),
            "n_iter": [int(x) for x in m.n_iter_]}


fp_policy = fingerprint(inner)
if Path(args.base_model).is_file():
    import joblib
    fp_base = fingerprint(joblib.load(args.base_model))
    check("politikadaki taban model = reports/v2/baseline/model.joblib (parametre parmak izi)", fp_policy == fp_base,
          fp_base, fp_policy)

df = add_labels(normalize(pd.read_parquet(args.data)), "v2")
df["issue_h"] = harmonize_issue(df["label"], df["issue"])
train, _, test = time_split(df, "2020-12-31", "2021-12-31")
space = issue_space(train, ISSUE_MIN_COUNT)
issue_classes_expected = {p: sorted(map(str, set(apply_space(train[train["label"] == p], space))))
                          for p in sorted(train["label"].unique())}
issue_classes_actual = {p: sorted(engine.issue_classes(p)) for p in engine.products}
check("sorun sınıfları = eğitim verisinden yeniden hesaplanan sorun uzayı", issue_classes_actual == issue_classes_expected,
      None, None)
check("sorun sınıfları = MANIFEST", {p: sorted(c) for p, c in manifest["issue_stage"]["classes"].items()}
      == issue_classes_actual)
bad = []
for p, m in engine.issue_stage.models.items():
    if hasattr(m, "steps"):
        prm, lprm = m.steps[0][1].get_params(), m.steps[-1][1].get_params()
        if any(prm[k] != v for k, v in ISSUE_TFIDF.items()) or any(lprm[k] != v for k, v in BASE_LR.items()):
            bad.append(p)
check("sorun modeli parametreleri (her ürün)", not bad, [], bad)
check("sorun modeli eğitim satırı (MANIFEST)", manifest["issue_stage"]["rows"] == len(train), len(train),
      manifest["issue_stage"]["rows"])

# ------------------------------------------------------------------ B. davranış: test 2022-2025
test = test.copy().reset_index(drop=True)
y = test["label"].to_numpy()
check("test satırı", len(test) == base_metrics["n_test"], base_metrics["n_test"], len(test))

p_base = inner.predict_proba(test["text"])
pred_base = np.asarray(inner.classes_)[p_base.argmax(1)]
close("taban: accuracy", base_metrics["accuracy"], accuracy_score(y, pred_base))
close("taban: macro-F1", base_metrics["macro_f1"], f1_score(y, pred_base, average="macro"))
close("taban: ECE", base_metrics["ece"], expected_calibration_error(p_base.max(1), pred_base == y))

iso_test = jload("reports/v2/phase2/phase2_results.json")["methods"]["isotonic"]["test"]
proba = cal.predict_proba(test["text"])
conf, pred = proba.max(1), np.asarray(cal.classes_)[proba.argmax(1)]
y_idx = np.searchsorted(np.asarray(cal.classes_), y)
close("isotonic politika: accuracy", iso_test["accuracy"], accuracy_score(y, pred))
close("isotonic politika: macro-F1", iso_test["macro_f1"], f1_score(y, pred, average="macro"))
close("isotonic politika: ECE", iso_test["ece"], expected_calibration_error(conf, pred == y))
close("isotonic politika: Brier", iso_test["brier"], brier_score(proba, y_idx))

# ürün kuyruğu (0,83) ve Top-k sorun önerileri
p5 = jload("reports/phase5/phase5_eval.json")["baseline_policy"]["evaluation"]["test"]
test["issue_y"] = apply_space(test, space)
auto = conf >= policy.threshold


def topk_hit(products, k):
    hit = np.zeros(len(test), dtype=bool)
    for p in np.unique(products):
        m = products == p
        if p not in engine.issue_stage.models:
            continue
        model = engine.issue_stage.models[p]
        pr = np.asarray(model.predict_proba(list(test.loc[m, "text"])))
        top = np.asarray(model.classes_)[np.argsort(-pr, axis=1, kind="stable")[:, :k]]
        hit[m] = (top == test.loc[m, "issue_y"].to_numpy()[:, None]).any(1)
    return hit


true_top1, true_top3 = topk_hit(y, 1), topk_hit(y, 3)
# Aşama 5 tanımı: tahmin edilen ürün senaryosunda isabet, ürünün de doğru olmasını gerektirir
pred_top1, pred_top3 = topk_hit(pred, 1) & (pred == y), topk_hit(pred, 3) & (pred == y)
years = test["date_received"].dt.year.to_numpy()
summary = {}
for key in ["all"] + sorted(k for k in p5 if k != "all"):
    m = np.ones(len(test), bool) if key == "all" else years == int(key)
    exp = p5[key]
    a = auto & m
    got = {"rows": int(m.sum()), "product_queue_auto": int(a.sum()),
           "product_queue_auto_share": float(a.sum() / m.sum()),
           "product_error_in_auto": float((pred[a] != y[a]).mean()),
           "product_accuracy_all": float((pred[m] == y[m]).mean()),
           "issue_all": {"true_product_top1": float(true_top1[m].mean()), "true_product_top3": float(true_top3[m].mean()),
                         "pred_product_top1": float(pred_top1[m].mean()), "pred_product_top3": float(pred_top3[m].mean())}}
    summary[key] = got
    check(f"[{key}] satır / otomatik kuyruk sayısı", (got["rows"], got["product_queue_auto"])
          == (exp["rows"], exp["product_queue_auto"]), (exp["rows"], exp["product_queue_auto"]),
          (got["rows"], got["product_queue_auto"]))
    for f in ("product_queue_auto_share", "product_error_in_auto", "product_accuracy_all"):
        close(f"[{key}] {f}", exp[f], got[f])
    for f, v in got["issue_all"].items():
        close(f"[{key}] sorun {f}", exp["issue_all"][f], v)

# ------------------------------------------------------------------ C. yeniden üretilen raporlar (isteğe bağlı)
IGNORED = re.compile(r"seconds|^python$|^model_sha256$")


def diff(a, b, path=""):
    out = []
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            p = f"{path}.{k}" if path else k
            if IGNORED.search(k):
                continue
            if k not in a or k not in b:
                out.append(p)
            else:
                out += diff(a[k], b[k], p)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [path]
        for i, (x, z) in enumerate(zip(a, b)):
            out += diff(x, z, f"{path}[{i}]")
    elif isinstance(a, float) or isinstance(b, float):
        if not (isinstance(a, (int, float)) and isinstance(b, (int, float)) and abs(a - b) <= TOL):
            out.append(path)
    elif a != b:
        out.append(path)
    return out


if args.regenerated:
    regen = Path(args.regenerated)
    for f in sorted(regen.rglob("*.json")) + sorted(regen.rglob("*.csv")):
        rel = f.relative_to(regen)
        orig = ROOT / "reports" / rel
        if not orig.is_file():
            continue
        if f.suffix == ".json":
            d = diff(json.loads(orig.read_text()), json.loads(f.read_text()))
            check(f"yeniden üretilen rapor = depodaki: reports/{rel}", not d, [], d[:10])
        else:
            check(f"yeniden üretilen rapor = depodaki: reports/{rel}", orig.read_bytes() == f.read_bytes())

ok = all(c["ok"] for c in checks)
result = {
    "verdict": "PASS" if ok else "FAIL",
    "model_version": engine.version,
    "files": manifest["files"],
    "manifest_created": manifest.get("created"),
    "code_commit": manifest.get("code_commit"),
    "environment": {"python": manifest.get("python"), "scikit-learn": sklearn.__version__, "numpy": np.__version__,
                    "pandas": pd.__version__, "scipy": scipy.__version__},
    "product_model_fingerprint": fp_policy,
    "test_summary": summary,
    "n_checks": len(checks), "n_failed": sum(not c["ok"] for c in checks),
    "checks": checks,
}
Path(args.out).parent.mkdir(parents=True, exist_ok=True)
Path(args.out).write_text(json.dumps(result, indent=1, ensure_ascii=False, default=str))
print(f"\n{result['verdict']}: {len(checks) - result['n_failed']}/{len(checks)} denetim geçti -> {args.out}")
sys.exit(0 if ok else 1)
