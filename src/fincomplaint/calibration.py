"""Olasılık kalibrasyonu: eğitilmiş modelin güven skorlarını doğrulama verisiyle düzeltme ve ölçme.

Model eğitim verisinde (2017-2020) eğitilir ve dondurulur; kalibrasyon yalnızca doğrulama yılında (2021) öğrenilir.
Yöntem seçimi ve eşik seçimi için doğrulama içinde çapraz (out-of-fold) olasılıklar kullanılır;
böylece kalibratörün gördüğü kayıt üzerinde ölçüm yapılmaz.
"""
from __future__ import annotations

import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.frozen import FrozenEstimator
from sklearn.model_selection import StratifiedKFold

METHODS = ("none", "sigmoid", "isotonic", "temperature")


class Uncalibrated:
    """Kalibrasyonsuz modeli kalibratörlerle aynı arayüzle sunar."""

    def __init__(self, model):
        self.model = model
        self.classes_ = model.classes_

    def predict_proba(self, texts):
        return self.model.predict_proba(texts)


def fit_calibrator(model, texts, labels, method: str):
    if method == "none":
        return Uncalibrated(model)
    return CalibratedClassifierCV(FrozenEstimator(model), method=method).fit(texts, labels)


def out_of_fold_proba(model, texts, labels, method: str, n_splits: int = 5, seed: int = 42) -> np.ndarray:
    """Doğrulama kümesinde her kaydın olasılığını, o kaydı görmemiş bir kalibratörle hesaplar."""
    texts, labels = np.asarray(texts, dtype=object), np.asarray(labels)
    proba = np.zeros((len(texts), len(model.classes_)))
    for fit_idx, held_idx in StratifiedKFold(n_splits, shuffle=True, random_state=seed).split(texts, labels):
        cal = fit_calibrator(model, texts[fit_idx], labels[fit_idx], method)
        assert list(cal.classes_) == list(model.classes_)
        proba[held_idx] = cal.predict_proba(texts[held_idx])
    return proba


def brier_score(proba: np.ndarray, y_idx: np.ndarray) -> float:
    """Çok sınıflı Brier skoru: olasılık vektörü ile tek-sıcak gerçek etiket arasındaki karesel fark (0 en iyi, 2 en kötü)."""
    onehot = np.zeros_like(proba)
    onehot[np.arange(len(y_idx)), y_idx] = 1
    return float(((proba - onehot) ** 2).sum(1).mean())


def log_loss(proba: np.ndarray, y_idx: np.ndarray, eps: float = 1e-15) -> float:
    return float(-np.log(np.clip(proba[np.arange(len(y_idx)), y_idx], eps, 1)).mean())


def reliability_bins(confidence: np.ndarray, correct: np.ndarray, bins: int = 15) -> list[dict]:
    """Güvenilirlik diyagramı için her aralıktaki ortalama güven ve gerçek doğruluk."""
    edges = np.linspace(0, 1, bins + 1)
    out = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        mask = (confidence > lo) & (confidence <= hi)
        if mask.any():
            out.append({"lo": float(lo), "hi": float(hi), "n": int(mask.sum()),
                        "confidence": float(confidence[mask].mean()), "accuracy": float(correct[mask].mean())})
    return out
