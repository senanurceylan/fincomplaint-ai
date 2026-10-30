"""Karar modülü: kalibre edilmiş güven eşiğin üstündeyse AUTO_ROUTE, altındaysa HUMAN_REVIEW."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from .prepare import clean_text

AUTO_ROUTE = "AUTO_ROUTE"
HUMAN_REVIEW = "HUMAN_REVIEW"


@dataclass
class DecisionPolicy:
    calibrated_model: object        # predict_proba(temiz_metinler) ve classes_ sağlayan nesne
    threshold: float                # yalnızca doğrulama verisiyle seçilir
    meta: dict = field(default_factory=dict)

    def decide_proba(self, proba: np.ndarray) -> pd.DataFrame:
        conf = proba.max(1)
        return pd.DataFrame({
            "label": np.asarray(self.calibrated_model.classes_)[proba.argmax(1)],
            "confidence": conf,
            "decision": np.where(conf >= self.threshold, AUTO_ROUTE, HUMAN_REVIEW),
        })

    def decide(self, narratives) -> pd.DataFrame:
        """Ham şikâyet metinleri -> tahmin edilen ürün, kalibre güven ve karar."""
        texts = [clean_text(t) for t in narratives]
        return self.decide_proba(self.calibrated_model.predict_proba(texts))

    def save(self, path: str | Path) -> None:
        joblib.dump(self, path)

    @staticmethod
    def load(path: str | Path) -> "DecisionPolicy":
        return joblib.load(path)
