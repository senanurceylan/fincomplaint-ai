"""Kaydedilmiş modeli yükleyip ham şikâyet metninden ürün tahmini yapar.

Model dosyası yalnızca TF-IDF + Lojistik Regresyon'u içerir; metin temizliği (clean_text) burada uygulanır,
böylece eğitimdeki ön işleme ile tahmindeki ön işleme aynı kalır.
"""
from __future__ import annotations

from pathlib import Path

import joblib
import numpy as np

from .prepare import clean_text


def load_model(path: str | Path):
    return joblib.load(path)


def predict(model, narratives) -> tuple[np.ndarray, np.ndarray]:
    """Ham metinler -> (tahmin edilen sınıf, güven)."""
    proba = model.predict_proba([clean_text(t) for t in narratives])
    return model.classes_[proba.argmax(1)], proba.max(1)
