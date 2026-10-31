"""Model İzleme ekranı için raporlardan sürümlü, statik bir JSON üretir.

Bu dosyadaki her sayı `reports/` altındaki kayıtlı deney çıktılarından okunur; elle yazılmış ölçüm yoktur.
Bunlar ÇEVRİMDIŞI deney sonuçlarıdır (CFPB test 2022–2025). Canlı operasyon verisi değildir ve arayüzde
ayrı gösterilir.

Çalıştır:  python scripts/build_research_json.py            # frontend/src/content/research-results.json yazar
           python scripts/build_research_json.py --check    # dosya güncel değilse 1 ile çıkar (CI'da pytest yapar)
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "frontend" / "src" / "content" / "research-results.json"
SCHEMA_VERSION = 1
YEARS = ["2022", "2023", "2024", "2025"]

SOURCES = {
    "baseline": "reports/v2/baseline/metrics.json",
    "phase3": "reports/phase3/phase3_results.json",
    "phase4": "reports/phase4/phase4_results.json",
    "phase5": "reports/phase5/phase5_eval.json",
    "phase5_products": "reports/phase5/issue_topk_by_product_test.csv",
}
REPORTS = {
    "Aşama 1": "reports/ASAMA1_SONUCLAR.md",
    "Aşama 2": "reports/ASAMA2_SONUCLAR.md",
    "Etiket v2": "reports/v2/ETIKET_V2_SONUCLAR.md",
    "Eşik kararı": "reports/v2/class_thresholds/SINIF_ESIK_DENEYI.md",
    "Aşama 3": "reports/phase3/ASAMA3_SONUCLAR.md",
    "Aşama 4": "reports/phase4/ASAMA4_SONUCLAR.md",
    "Aşama 5": "reports/phase5/ASAMA5_SONUCLAR.md",
}


def r4(x):
    return None if x is None else round(float(x), 4)


def load(key):
    return json.loads((ROOT / SOURCES[key]).read_text(encoding="utf-8"))


def sha(path: str) -> str:
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def build() -> dict:
    base, p3, p4, p5 = load("baseline"), load("phase3"), load("phase4"), load("phase5")
    ts, rs = base["time_split"], base["random_split"]
    per_class = [{"product": k, "precision": r4(v["precision"]), "recall": r4(v["recall"]), "f1": r4(v["f1-score"]),
                  "support": int(v["support"])}
                 for k, v in ts["per_class"].items() if isinstance(v, dict) and k not in ("macro avg", "weighted avg")]
    per_class.sort(key=lambda r: -r["f1"])

    bp = p5["baseline_policy"]
    ev = bp["evaluation"]["test"]

    def product_row(key, d):
        return {"split": key, "rows": d["rows"], "auto_share": r4(d["product_queue_auto_share"]),
                "auto_count": d["product_queue_auto"], "product_error_in_auto": r4(d["product_error_in_auto"]),
                "product_error_ci95": [r4(x) for x in d["product_error_in_auto_ci95"]],
                "product_review_load": d["product_review_load"], "issue_review_load": d["issue_review_load"]}

    def issue_row(key, d):
        i = d["issue_all"]
        return {"split": key, "rows": i["rows"], "true_product_top1": r4(i["true_product_top1"]),
                "true_product_top3": r4(i["true_product_top3"]), "pred_product_top1": r4(i["pred_product_top1"]),
                "pred_product_top3": r4(i["pred_product_top3"])}

    def group_row(name, i):
        return {"group": name, "rows": i["rows"], "true_product_top1": r4(i["true_product_top1"]),
                "true_product_top3": r4(i["true_product_top3"]), "pred_product_top1": r4(i["pred_product_top1"]),
                "pred_product_top3": r4(i["pred_product_top3"])}

    with open(ROOT / SOURCES["phase5_products"], encoding="utf-8") as f:
        per_product = [{"product": r["product"], "rows": int(r["rows"]), "issue_classes": int(r["issue_classes"]),
                        "true_product_top1": r4(r["true_product_top1"]), "true_product_top3": r4(r["true_product_top3"])}
                       for r in csv.DictReader(f)]
    per_product.sort(key=lambda r: -r["true_product_top3"])

    a0 = p4["evaluation"]["A0_old_product_policy"]["test"]
    sel = p4["selection_val_B"]
    method_names = {"A_product_only": "A: yalnız ürün güveni", "B_two_thresholds": "B: ürün ve sorun için iki eşik",
                    "C1_joint": "C1: ortak çarpım", "C2_joint": "C2: ortak meta-model"}
    selection = [{"method": method_names[k], "auto_share_val_B": r4(sel[k]["coverage"]), "n_auto": sel[k]["n_auto"],
                  "threshold_found": sel[k]["n_auto"] > 0} for k in method_names]
    class_found = any(v["n_auto"] > 0 for v in sel["C_class"].values())
    selection.append({"method": "C sınıf: ürün başına eşik", "auto_share_val_B": 0.0 if not class_found else None,
                      "n_auto": sum(v["n_auto"] for v in sel["C_class"].values()), "threshold_found": class_found})
    mc = p4["val_B_error_of_most_confident"]
    mc_names = {"A": "A ürün güveni", "naive": "B güveni (ürün × sorun)", "C1": "C1", "C2": "C2"}
    most_confident = [{"method": mc_names[k], "top_30": r4(v["top_30"]), "top_100": r4(v["top_100"]),
                       "top_1000": r4(v["top_1000"]), "top_5pct": r4(v["top_4102"])} for k, v in mc.items()
                      if k in mc_names]
    top5 = p4["top5pct_val_B_errors"]

    rc = p5["experiment_recalibration_val2021_full"]
    rct = rc["results"]["test"]

    st = p3["test"]
    return {
        "schema_version": SCHEMA_VERSION,
        "kind": "OFFLINE_EXPERIMENT",
        "generated_by": "scripts/build_research_json.py",
        "disclaimer": ("Çevrimdışı deney sonuçları: CFPB alt kümesi, eğitim 2017–2020, eşik seçimi yalnızca 2021 "
                       "doğrulamasında, test 2022–2025 hiçbir seçimde kullanılmadı. Canlı operasyon verisi değildir."),
        "sources": [{"path": p, "sha256": sha(p)} for p in SOURCES.values()],
        "reports": [{"title": t, "path": p} for t, p in REPORTS.items()],
        "dataset": {"label_version": "v2", "train_rows": ts["n_train"], "test_rows": ts["n_test"],
                    "train_years": "2017–2020", "validation_year": "2021", "test_years": "2022–2025"},
        "phase1_product_model": {
            "model": "TF-IDF + Lojistik Regresyon (kalibrasyonsuz), veri v2",
            "time_split": {"accuracy": r4(ts["accuracy"]), "macro_f1": r4(ts["macro_f1"]), "ece": r4(ts["ece"])},
            "random_split": {"accuracy": r4(rs["accuracy"]), "macro_f1": r4(rs["macro_f1"]), "ece": r4(rs["ece"])},
            "accuracy_by_year": [{"year": y, "accuracy": r4(ts["accuracy_by_year"][y])} for y in YEARS],
            "per_class": per_class,
        },
        "product_policy": {
            "scope": "Yalnızca ürün sınıflandırması. Eşik ve %5 hedefi sorun önerileri için geçerli değildir.",
            "method": bp["method"], "threshold": bp["threshold"], "target_error": 0.05,
            "meaning": "Güven ≥ eşik ise şikâyet yalnızca ürün kuyruğuna otomatik atanır; sorunu yine uzman seçer.",
            "test_all": product_row("all", ev["all"]),
            "by_year": [{"year": y, **product_row(y, ev[y])} for y in YEARS],
            "val_B": product_row("val_B", bp["evaluation"]["val_B"]["all"]),
        },
        "issue_suggestions": {
            "scope": ("Top-1/Top-3 isabeti: uzmanın seçtiği sorunun önerilen ilk 1/3 içinde olma oranı. Öneri skorları "
                      "kalibre olasılık değildir; sorun hiçbir zaman otomatik atanmaz."),
            "issue_classes_total": p3["taxonomy"]["total_issue_classes"],
            "test_all": issue_row("all", ev["all"]),
            "by_year": [{"year": y, **issue_row(y, ev[y])} for y in YEARS],
            "by_group": [group_row("Ürün kuyruğuna otomatik atanan", ev["all"]["issue_auto"]),
                         group_row("Ürünü uzmana giden", ev["all"]["issue_human"])],
            "per_product": per_product,
        },
        "phase3_issue_model": {
            "given_true_product": {"accuracy": r4(st["stage2_given_true_product"]["issue"]["accuracy"]),
                                   "macro_f1": r4(st["stage2_given_true_product"]["issue"]["macro_f1"])},
            "majority_baseline": {"accuracy": r4(st["majority_given_true_product"]["issue"]["accuracy"]),
                                  "macro_f1": r4(st["majority_given_true_product"]["issue"]["macro_f1"])},
            "by_year": [{"year": y,
                         "issue_accuracy": r4(st["stage2_given_true_product"]["by_year"][y]["accuracy"]),
                         "joint_accuracy": r4(st["two_stage"]["joint_by_year"][y]["accuracy"])} for y in YEARS],
            "joint_accuracy_all": r4(st["two_stage"]["joint"]["accuracy"]),
        },
        "phase4_joint_target": {
            "target_error": p4["settings"]["max_error"],
            "achieved": any(s["threshold_found"] for s in selection),
            "conclusion": ("%5 ortak (ürün + sorun) hata hedefi 2021 doğrulamasında (VAL-B) hiçbir yöntemle "
                           "sağlanamadı. Ürün + sorun çifti otomatikleştirilmiyor; sorunu her zaman uzman seçiyor."),
            "selection_val_B": selection,
            "val_B_rows": p4["rows"]["val_B"],
            "most_confident_error_val_B": most_confident,
            "top5pct_errors": {"n_top": top5["n_top"], "n_wrong": top5["n_wrong"],
                               "product_wrong": top5["product_wrong"],
                               "issue_wrong_product_right": top5["issue_wrong_product_right"]},
            "old_product_policy_by_year": [
                {"year": y, "auto_share": r4(a0[y]["coverage"]), "joint_error": r4(a0[y]["auto_joint_error"]),
                 "product_error": r4(a0[y]["auto_product_error"])} for y in YEARS],
            "old_product_policy_all": {"auto_share": r4(a0["all"]["coverage"]),
                                       "joint_error": r4(a0["all"]["auto_joint_error"]),
                                       "product_error": r4(a0["all"]["auto_product_error"])},
        },
        "recalibration_experiment": {
            "used_in_backend": False,
            "note": "Ayrı deney: genişletilmiş 2021 ile yeniden kalibrasyon. Backend 0,83 baseline'ı kullanıyor.",
            "threshold": rc["threshold"],
            "by_year": [{"year": y,
                         "baseline_auto_share": r4(rct["baseline_0.83"][y]["coverage"]),
                         "baseline_error": r4(rct["baseline_0.83"][y]["product_error"]),
                         "recal_auto_share": r4(rct["recalibrated"][y]["coverage"]),
                         "recal_error": r4(rct["recalibrated"][y]["product_error"])} for y in YEARS],
        },
    }


def render(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    text = render(build())
    if args.check:
        ok = OUT.is_file() and OUT.read_text(encoding="utf-8") == text
        print("güncel" if ok else f"güncel değil: {OUT.relative_to(ROOT)}; betiği çalıştırın")
        return 0 if ok else 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    print(f"yazıldı: {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
