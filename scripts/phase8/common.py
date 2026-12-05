"""Aşama 8 ortak yardımcıları: bölmeleri yükleme, test kilidi, sınıf ağırlıkları, cihaz seçimi.

Temel sistemi (src/fincomplaint, backend, frontend) değiştirmez; yalnızca okur.
"""
import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from fincomplaint.data import normalize  # noqa: E402
from fincomplaint.prepare import add_labels, clean_text  # noqa: E402

MANIFEST = ROOT / "reports/phase8/splits_manifest.json"
PREREG = ROOT / "reports/phase8/ON_KAYIT.md"
DEV_SPLITS = ("TRAIN", "D_ES", "D_HP")


def content_sha(ids: pd.DataFrame) -> str:
    rows = sorted(zip(ids["complaint_id"].astype(str), ids["split"]))
    return hashlib.sha256("".join(f"{i},{s}\n" for i, s in rows).encode("utf-8")).hexdigest()


def load_splits(names=DEV_SPLITS, data_dir="data", allow_test: bool = False) -> dict[str, pd.DataFrame]:
    """Bölmeleri metin ve etiketle döndür. TEST ve K yalnızca açıkça istenirse yüklenir.

    TEST, ön kayıt dosyası (ON_KAYIT.md) depoya işlenmeden ve allow_test=True verilmeden yüklenmez.
    """
    names = tuple(names)
    if "TEST" in names:
        if not allow_test:
            raise PermissionError("TEST kilitli: yalnızca ön kayıttan sonra, son değerlendirme betiği yükleyebilir.")
        if not PREREG.exists():
            raise PermissionError("TEST kilitli: reports/phase8/ON_KAYIT.md yok.")
    data_dir = Path(data_dir)
    ids = pd.read_parquet(data_dir / "phase8/splits.parquet")
    man = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if content_sha(ids) != man["splits_dosyasi"]["icerik_sha256"]:
        raise ValueError("splits.parquet içeriği manifestle uyuşmuyor; veri paketini yeniden doğrula.")

    sub = add_labels(normalize(pd.read_parquet(data_dir / "subset_v2.parquet")), "v2")
    sub["year"] = sub["date_received"].dt.year
    val = pd.read_parquet(data_dir / "val2021_full.parquet")
    val["text"] = val["narrative"].map(clean_text)
    val["year"] = pd.to_datetime(val["date_received"]).dt.year
    cols = ["complaint_id", "text", "label", "year"]
    pool = pd.concat([sub[cols], val[cols]], ignore_index=True).drop_duplicates("complaint_id")

    out = {}
    for name in names:
        want = ids.loc[ids["split"] == name, ["complaint_id"]]
        part = want.merge(pool, on="complaint_id", how="left", validate="one_to_one")
        if part["text"].isna().any() or len(part) != man["sayilar"][name]:
            raise ValueError(f"{name}: beklenen {man['sayilar'][name]} kayıt bulunamadı.")
        out[name] = part.reset_index(drop=True)
    return out


def class_list(train: pd.DataFrame) -> list[str]:
    """Temel modeldeki sıra: scikit-learn classes_ = sıralı etiketler."""
    return sorted(train["label"].unique())


def balanced_weights(y: np.ndarray, n_classes: int) -> np.ndarray:
    """scikit-learn class_weight='balanced' ile aynı formül: n / (k * n_c)."""
    counts = np.bincount(y, minlength=n_classes)
    return len(y) / (n_classes * counts)


def stratified_sample(df: pd.DataFrame, n: int, seed: int = 42) -> pd.DataFrame:
    """Ürün oranlarını koruyarak tam n kayıt (en büyük kalan yöntemi; make_splits ile aynı kural), karıştırılmış."""
    share = df["label"].value_counts(normalize=True).sort_index() * n
    k = share.astype(int)
    k[(share - k).sort_values(ascending=False, kind="mergesort").index[:n - int(k.sum())]] += 1
    parts = [g.sample(n=int(k[lab]), random_state=seed) for lab, g in df.groupby("label", sort=True)]
    return pd.concat(parts).sample(frac=1.0, random_state=seed).reset_index(drop=True)


def pick_device(name: str = "auto"):
    import torch
    if name != "auto":
        return torch.device(name)
    if torch.backends.mps.is_available():
        return torch.device("mps")
    if torch.cuda.is_available():
        return torch.device("cuda")
    return torch.device("cpu")


def device_memory_mb(device) -> float | None:
    import torch
    if device.type == "mps":
        return torch.mps.driver_allocated_memory() / 2**20
    if device.type == "cuda":
        return torch.cuda.max_memory_allocated() / 2**20
    return None


def process_rss_mb() -> float | None:
    try:
        import resource
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return rss / 2**20 if sys.platform == "darwin" else rss / 2**10  # macOS bayt, Linux KB verir
    except Exception:
        return None


def set_seed(seed: int) -> None:
    import random

    import torch
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    os.environ.setdefault("PYTHONHASHSEED", str(seed))
