"""İki aşamalı sınıflandırma: önce ürün, sonra o ürünün sorun (Issue) sınıflandırıcısı."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

from .issues import OTHER


def build_issue_model(max_features: int = 100_000):
    return make_pipeline(
        TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=max_features, sublinear_tf=True),
        LogisticRegression(max_iter=2000, C=4.0, class_weight="balanced"),
    )


class ConstantModel:
    """Eğitimde tek sorunu olan ürünler için."""

    def __init__(self, label):
        self.classes_ = np.array([label])

    def predict_proba(self, texts):
        return np.ones((len(texts), 1))


@dataclass
class IssueStage:
    models: dict = field(default_factory=dict)      # ürün -> sorun modeli

    def fit(self, texts: pd.Series, products: pd.Series, issues: pd.Series, max_features: int = 100_000):
        for prod in sorted(products.unique()):
            mask = (products == prod).to_numpy()
            y = issues[mask]
            self.models[prod] = (ConstantModel(y.iloc[0]) if y.nunique() == 1
                                 else build_issue_model(max_features).fit(texts[mask], y))
        return self

    def predict(self, texts: pd.Series, products) -> tuple[np.ndarray, np.ndarray]:
        """Verilen ürünlere göre sorun tahmini ve güveni. Bilinmeyen ürün -> Diğer, güven 0."""
        texts, products = pd.Series(list(texts)), np.asarray(products)
        pred = np.full(len(texts), OTHER, dtype=object)
        conf = np.zeros(len(texts))
        for prod, model in self.models.items():
            mask = products == prod
            if mask.any():
                proba = model.predict_proba(texts[mask])
                pred[mask] = model.classes_[proba.argmax(1)]
                conf[mask] = proba.max(1)
        return pred, conf
