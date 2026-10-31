"""Model katmanı: güvenli yükleme, ürün tahmini + güven kararı, Top-k sorun önerisi.

Güvenlik: .joblib dosyaları pickle tabanlıdır ve yüklenirken kod çalıştırabilir. Bu yüzden yalnızca
- yapılandırılan model klasörünün içindeki,
- MANIFEST.json'da adı geçen ve
- SHA256 değeri manifest'tekiyle birebir eşleşen
dosyalar yüklenir. Manifest'i modeli üreten kişi kendi makinesinde scripts/export_models.py ile oluşturur.
Başka kaynaktan gelen model dosyası asla yüklenmemelidir.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

import joblib
import numpy as np

from ..prepare import clean_text

AUTO_ASSIGN = "AUTO_ASSIGN_PRODUCT_QUEUE"
PRODUCT_REVIEW = "PRODUCT_REVIEW"
MIN_CLEAN_CHARS = 20          # eğitim verisindeki alt sınırla aynı
REQUIRED_FILES = ("product_policy.joblib", "issue_stage.joblib")


class ModelIntegrityError(RuntimeError):
    """Model dosyası eksik, manifest dışı ya da SHA256 uyuşmuyor."""


class TextTooShortError(ValueError):
    pass


def _sha256(path: Path) -> str:
    d = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            d.update(chunk)
    return d.hexdigest()


def verify_and_load(model_dir: str | Path, name: str, manifest: dict):
    root = Path(model_dir).resolve()
    path = (root / name).resolve()
    if path.parent != root:
        raise ModelIntegrityError(f"model klasörü dışında dosya: {name}")
    expected = manifest.get("files", {}).get(name)
    if not expected:
        raise ModelIntegrityError(f"manifest'te yok: {name}")
    if not path.is_file():
        raise ModelIntegrityError(f"dosya bulunamadı: {path}")
    actual = _sha256(path)
    if actual != expected:
        raise ModelIntegrityError(f"SHA256 uyuşmuyor: {name} (beklenen {expected[:12]}…, bulunan {actual[:12]}…)")
    return joblib.load(path)


@dataclass
class Engine:
    product_policy: object        # decision.DecisionPolicy: calibrated_model + threshold
    issue_stage: object           # two_stage.IssueStage: ürün -> sorun modeli
    version: str = "dev"
    manifest: dict = field(default_factory=dict)

    @property
    def threshold(self) -> float:
        return float(self.product_policy.threshold)

    @property
    def products(self) -> list[str]:
        return [str(c) for c in self.product_policy.calibrated_model.classes_]

    def issue_classes(self, product: str) -> list[str]:
        model = self.issue_stage.models.get(product)
        return [] if model is None else [str(c) for c in model.classes_]

    @staticmethod
    def clean(narrative: str) -> str:
        text = clean_text(narrative or "")
        if len(text) < MIN_CLEAN_CHARS:
            raise TextTooShortError(f"temizlenmiş metin en az {MIN_CLEAN_CHARS} karakter olmalı")
        return text

    def suggest_issues(self, narrative: str, product: str, k: int = 3) -> list[dict]:
        """Verilen ürünün sorun modelinden ilk k öneri. Skorlar sıralama içindir, kalibre olasılık değildir."""
        if product not in self.issue_stage.models:
            raise KeyError(product)
        model = self.issue_stage.models[product]
        p = np.asarray(model.predict_proba([self.clean(narrative)])[0])
        order = np.argsort(-p, kind="stable")[:k]
        return [{"rank": i + 1, "issue": str(model.classes_[j]), "score": round(float(p[j]), 4)}
                for i, j in enumerate(order)]

    def analyze(self, narrative: str, k: int = 3) -> dict:
        text = self.clean(narrative)
        cal = self.product_policy.calibrated_model
        p = np.asarray(cal.predict_proba([text])[0])
        order = np.argsort(-p, kind="stable")
        product, conf = str(cal.classes_[order[0]]), float(p[order[0]])
        decision = AUTO_ASSIGN if conf >= self.threshold else PRODUCT_REVIEW
        return {
            "product": product,
            "product_confidence": round(conf, 4),
            "product_alternatives": [{"product": str(cal.classes_[j]), "confidence": round(float(p[j]), 4)}
                                     for j in order[:3]],
            "threshold": self.threshold,
            "decision": decision,
            "issue_suggestions_for": product,
            "issue_suggestions": self.suggest_issues(narrative, product, k),
            "model_version": self.version,
        }


def load_engine(model_dir: str | Path) -> Engine:
    root = Path(model_dir)
    mpath = root / "MANIFEST.json"
    if not mpath.is_file():
        raise ModelIntegrityError(f"MANIFEST.json bulunamadı: {mpath}. Önce: python scripts/export_models.py")
    manifest = json.loads(mpath.read_text())
    policy = verify_and_load(root, "product_policy.joblib", manifest)
    stage = verify_and_load(root, "issue_stage.joblib", manifest)
    version = "fc-" + manifest["files"]["product_policy.joblib"][:8] + "-" + manifest["files"]["issue_stage.joblib"][:8]
    return Engine(policy, stage, version, manifest)
