"""Backend'in kullanacağı modelleri yerel models/ klasörüne dışa aktarır ve SHA256 manifest'i yazar.

- product_policy.joblib : Aşama 2-3 ana ürün politikası (v2 modeli + isotonic, eşik 0,83), olduğu gibi kopyalanır.
  Bu, Aşama 5'in BASELINE ürün politikasıdır. Genişletilmiş 2021 ile yeniden kalibrasyon ayrı bir deneydir
  (scripts/phase5_cascade_eval.py) ve backend'de varsayılan değildir.
- issue_stage.joblib    : her ürün için sorun modeli (Aşama 3 ayarları, 2017-2020 eğitim verisi; deterministik).
- MANIFEST.json         : dosyaların SHA256 değerleri, kaynak veri özetleri ve sürüm bilgisi.

Model dosyaları GitHub'a gitmez (.gitignore: models/, *.joblib). Backend yalnızca MANIFEST.json'daki SHA256 ile
eşleşen dosyaları yükler (fincomplaint.api.engine.load_engine).

Çalıştır: python scripts/export_models.py
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import joblib
import pandas as pd
import sklearn

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fincomplaint.data import normalize  # noqa: E402
from fincomplaint.decision import DecisionPolicy  # noqa: E402
from fincomplaint.issues import apply_space, harmonize_issue, issue_space  # noqa: E402
from fincomplaint.prepare import add_labels, time_split  # noqa: E402
from fincomplaint.two_stage import IssueStage  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("--data", default="data/subset_v2.parquet")
parser.add_argument("--policy", default="reports/v2/decision_main/decision_policy.joblib")
parser.add_argument("--min-count", type=int, default=30)
parser.add_argument("--max-features", type=int, default=100_000)
parser.add_argument("--out", default="models")
args = parser.parse_args()


def sha256(path) -> str:
    d = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            d.update(chunk)
    return d.hexdigest()


out = Path(args.out)
out.mkdir(parents=True, exist_ok=True)
t0 = time.time()

policy = DecisionPolicy.load(args.policy)
assert policy.meta.get("method") == "isotonic" and policy.threshold == 0.83, policy.meta
shutil.copyfile(args.policy, out / "product_policy.joblib")

df = add_labels(normalize(pd.read_parquet(args.data)), "v2")
df["issue_h"] = harmonize_issue(df["label"], df["issue"])
train, _, _ = time_split(df, "2020-12-31", "2021-12-31")
train = train.copy()
space = issue_space(train, args.min_count)
train["issue_y"] = apply_space(train, space)
stage = IssueStage().fit(train["text"], train["label"], train["issue_y"], max_features=args.max_features)
joblib.dump(stage, out / "issue_stage.joblib")

try:
    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
except Exception:      # noqa: BLE001
    commit = None
manifest = {
    "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
    "code_commit": commit,
    "sklearn_version": sklearn.__version__,
    "python": sys.version.split()[0],
    "files": {name: sha256(out / name) for name in ("product_policy.joblib", "issue_stage.joblib")},
    "product_policy": {"source": args.policy, "method": "isotonic", "threshold": policy.threshold,
                       "max_error_target": 0.05, "target_refers_to": "yalnızca ürün hatası",
                       "classes": [str(c) for c in policy.calibrated_model.classes_]},
    "issue_stage": {"train": "2017-2020 alt kümesi (data/subset_v2.parquet)", "rows": len(train),
                    "min_count": args.min_count, "max_features": args.max_features,
                    "classes": {p: [str(c) for c in m.classes_] for p, m in stage.models.items()}},
    "data_sha256": {"subset_v2.parquet": sha256(args.data)},
}
(out / "MANIFEST.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
print(json.dumps({k: manifest[k] for k in ("files", "code_commit", "sklearn_version")}, indent=1))
print(f"{time.time() - t0:.0f} sn")
