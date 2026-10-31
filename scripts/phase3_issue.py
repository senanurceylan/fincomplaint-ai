"""Aşama 3: sorun (Issue) kategorileri ve iki aşamalı sınıflandırmanın ilk modeli (veri v2).

Önceden sabitlenen ayarlar: eğitim 2017-2020, doğrulama 2021, test 2022-2025; ürün içinde eğitimde
>= 30 örneği olan sorunlar ayrı sınıf, diğerleri "Diğer"; sorun modelleri TF-IDF (100 bin özellik) + LR.
Hiperparametre seçimi yapılmadı; test yalnızca ölçüm.

Karşılaştırılanlar:
- Çoğunluk: her ürün için eğitimde en sık sorun (alt sınır)
- Aşama 2 (gerçek ürün verilerek): sorun sınıflandırıcısının kendi başarısı
- İki aşamalı (uçtan uca): ürün = ana modelin isotonic kalibre tahmini, sorun = o ürünün modeli
- Düz model: tek sınıflandırıcı "ürün | sorun" ortak etiketiyle

Çalıştır: python scripts/phase3_issue.py
Çıktı:    reports/phase3/
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fincomplaint.data import normalize  # noqa: E402
from fincomplaint.decision import DecisionPolicy  # noqa: E402
from fincomplaint.issues import OTHER, apply_space, harmonize_issue, issue_space  # noqa: E402
from fincomplaint.prepare import add_labels, time_split  # noqa: E402
from fincomplaint.two_stage import IssueStage, build_issue_model  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("--data", default="data/subset_v2.parquet")
parser.add_argument("--label-version", default="v2", choices=["v1", "v2"])
parser.add_argument("--policy", default="reports/v2/decision_main/decision_policy.joblib")
parser.add_argument("--min-count", type=int, default=30)
parser.add_argument("--max-features", type=int, default=100_000)
parser.add_argument("--out", default="reports/phase3")
args = parser.parse_args()

out = Path(args.out)
out.mkdir(parents=True, exist_ok=True)
t0 = time.time()

df = add_labels(normalize(pd.read_parquet(args.data)), args.label_version)
df["issue_h"] = harmonize_issue(df["label"], df["issue"])
train, valid, test = time_split(df, "2020-12-31", "2021-12-31")
space = issue_space(train, args.min_count)
for part in (train, valid, test):
    part["issue_y"] = apply_space(part, space)
res = {"settings": vars(args)}

# Etiket uzayı ve uyumlaştırmanın etkisi
def unseen_share(raw_col):
    seen = set(zip(train["label"], train[raw_col]))
    return {n: float(np.mean([(l, i) not in seen for l, i in zip(p["label"], p[raw_col])]))
            for n, p in [("valid", valid), ("test", test)]}


res["taxonomy"] = {
    "raw_issues": int(df["issue"].nunique()),
    "harmonized_issues": int(df["issue_h"].nunique()),
    "product_issue_pairs_raw": int(df.groupby(["label", "issue"]).ngroups),
    "product_issue_pairs_harmonized": int(df.groupby(["label", "issue_h"]).ngroups),
    "classes_per_product": {k: len(v) + 1 for k, v in space.items()},       # + Diğer
    "total_issue_classes": int(sum(len(v) + 1 for v in space.values())),
    "unseen_in_train_raw": unseen_share("issue"),
    "unseen_in_train_harmonized": unseen_share("issue_h"),
    "other_share": {n: float((p["issue_y"] == OTHER).mean()) for n, p in [("train", train), ("valid", valid),
                                                                          ("test", test)]},
    "other_share_test_by_product": test.groupby("label")["issue_y"].apply(lambda s: float((s == OTHER).mean()))
                                       .to_dict(),
    "issue_counts_train": train.groupby(["label", "issue_y"]).size().rename("n").reset_index()
                               .to_dict("records"),
}
print(json.dumps({k: v for k, v in res["taxonomy"].items() if k != "issue_counts_train"}, indent=1,
                 ensure_ascii=False), flush=True)


def joint(df_):
    return (df_["label"] + " | " + df_["issue_y"]).to_numpy()


def scores(y_true, y_pred):
    return {"accuracy": float(accuracy_score(y_true, y_pred)),
            "macro_f1": float(f1_score(y_true, y_pred, average="macro"))}


def by_year(part, y_true, y_pred):
    yrs = part["date_received"].dt.year.to_numpy()
    return {int(y): scores(y_true[yrs == y], y_pred[yrs == y]) for y in sorted(set(yrs))}


# Çoğunluk alt sınırı
majority = train.groupby("label")["issue_y"].agg(lambda s: s.value_counts().index[0]).to_dict()

# 2. aşama: ürün içinde sorun modelleri (gerçek ürünle eğitilir)
t = time.time()
stage2 = IssueStage().fit(train["text"], train["label"], train["issue_y"], max_features=args.max_features)
res["stage2_train_seconds"] = round(time.time() - t, 1)

# 1. aşama: ana karar politikası (v2 modeli + isotonic)
policy = DecisionPolicy.load(args.policy)

# Düz model
t = time.time()
flat = build_issue_model(args.max_features).fit(train["text"], joint(train))
res["flat_train_seconds"] = round(time.time() - t, 1)

for name, part in [("valid", valid), ("test", test)]:
    yj, yi = joint(part), part["issue_y"].to_numpy()
    r = {"rows": len(part)}
    maj = part["label"].map(majority).to_numpy()
    r["majority_given_true_product"] = {"issue": scores(yi, maj),
                                        "joint": scores(yj, (part["label"] + " | " + maj).to_numpy())}

    pi_oracle, _ = stage2.predict(part["text"], part["label"])
    r["stage2_given_true_product"] = {"issue": scores(yi, pi_oracle), "joint": scores(yj, part["label"] + " | " + pi_oracle),
                                      "by_year": by_year(part, yi, pi_oracle)}
    per_prod = {}
    for prod, g in part.assign(pred=pi_oracle).groupby("label"):
        per_prod[prod] = {"rows": len(g), "n_classes": len(space.get(prod, ())) + 1,
                          **scores(g["issue_y"].to_numpy(), g["pred"].to_numpy()),
                          "majority_accuracy": float((g["issue_y"] == majority[prod]).mean())}
    r["stage2_per_product"] = per_prod

    dec = policy.decide_proba(policy.calibrated_model.predict_proba(part["text"]))
    prod_pred = dec["label"].to_numpy()
    pi_e2e, iconf = stage2.predict(part["text"], prod_pred)
    yhat_j = np.array([f"{p} | {i}" for p, i in zip(prod_pred, pi_e2e)])
    auto = (dec["decision"] == "AUTO_ROUTE").to_numpy()
    r["two_stage"] = {"product": scores(part["label"].to_numpy(), prod_pred), "joint": scores(yj, yhat_j),
                      "joint_by_year": by_year(part, yj, yhat_j),
                      "issue_correct_given_product_correct": float(
                          (pi_e2e == yi)[prod_pred == part["label"].to_numpy()].mean()),
                      "auto_route_product": {"coverage": float(auto.mean()),
                                             "product_error": float((prod_pred[auto] != part["label"].to_numpy()[auto]).mean()),
                                             "joint_accuracy_on_auto": float((yhat_j[auto] == yj[auto]).mean())}}

    yflat = flat.predict(part["text"])
    r["flat"] = {"joint": scores(yj, yflat), "joint_by_year": by_year(part, yj, yflat),
                 "product_from_joint": scores(part["label"].to_numpy(),
                                              np.array([s.split(" | ")[0] for s in yflat]))}
    res[name] = r
    print(name, json.dumps({k: v for k, v in r.items() if k in ("two_stage", "flat")}, ensure_ascii=False)[:600],
          flush=True)

# Sınıf bazlı (test, gerçek ürün verilerek) ayrıntı
rows = []
pi_oracle, _ = stage2.predict(test["text"], test["label"])
for (prod, iss), g in test.assign(pred=pi_oracle).groupby(["label", "issue_y"]):
    n_pred = int(((test["label"] == prod) & (pi_oracle == iss)).sum())
    tp = int((g["pred"] == iss).sum())
    rows.append({"product": prod, "issue": iss, "test_support": len(g),
                 "train_support": int(((train["label"] == prod) & (train["issue_y"] == iss)).sum()),
                 "recall": tp / len(g), "precision": tp / n_pred if n_pred else None})
pd.DataFrame(rows).round(4).sort_values(["product", "test_support"], ascending=[True, False]) \
    .to_csv(out / "issue_per_class_test.csv", index=False)

res["seconds_total"] = round(time.time() - t0, 1)
(out / "phase3_results.json").write_text(json.dumps(res, indent=2, ensure_ascii=False, default=float))
print(f"toplam {res['seconds_total']} sn")
