"""Uçtan uca iki aşamalı karar: ürün + sorun çiftinin birlikte doğru olma olasılığına göre AUTO_ROUTE / HUMAN_REVIEW.

Yöntemler (hepsinde hedef: otomatik yönlendirilen çiftlerde ortak hata <= max_error):
- A  "product_only": güven = kalibre ürün olasılığı; tahmin = ürün, sonra o ürünün sorun modeli (kademeli).
- B  "two_thresholds": ürün güveni >= t_p VE kendi başına kalibre edilmiş sorun güveni >= t_i.
- C1 "joint_product": tüm (ürün, sorun) çiftleri için P(ürün) * P(sorun | ürün); en yüksek çift seçilir
     (ürün yanlışsa sorun da yanlış olur, bu yüzden ürün belirsizliği çiftin skoruna doğrudan girer);
     skor ortak doğrulukla isotonic kalibre edilir.
- C2 "joint_meta": aynı çift tahmini; birkaç güven özelliğinden ortak doğruluğu tahmin eden lojistik meta-model.
- D  "all_human": hiçbir kayıt otomatik yönlendirilmez (güvenli taban).

Tüm kalibratörler ve eşikler yalnızca 2021 doğrulama verisinde öğrenilir: doğrulama ikiye bölünür,
A yarısında kalibratör/meta-model, B yarısında Clopper-Pearson üst sınırına göre eşik seçilir.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy.stats import beta
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression

from .decision import AUTO_ROUTE, HUMAN_REVIEW
from .issues import OTHER
from .prepare import clean_text

METHODS = ("A_product_only", "B_two_thresholds", "C1_joint_product", "C2_joint_meta", "D_all_human")


def clopper_pearson_upper(k: int, n: int, level: float = 0.95) -> float:
    """n denemede k hata için hata oranının tek yönlü üst güven sınırı."""
    if n == 0:
        return 1.0
    return 1.0 if k == n else float(beta.ppf(level, k + 1, n - k))


def clopper_pearson_interval(k: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    lo = 0.0 if k == 0 else float(beta.ppf(alpha / 2, k, n - k + 1))
    hi = 1.0 if k == n else float(beta.ppf(1 - alpha / 2, k + 1, n - k))
    return lo, hi


def select_threshold(score: np.ndarray, correct: np.ndarray, max_error: float, alpha: float,
                     grid: np.ndarray, min_n: int = 30, n_tests: int | None = None) -> dict:
    """Üst güven sınırı <= max_error olan en düşük eşik (en yüksek kapsam). Bonferroni: alpha / n_tests.

    Uygun eşik yoksa threshold = inf döner: hiçbir kayıt otomatik yönlendirilmez (eşik zorla gevşetilmez).
    """
    level = 1 - alpha / (n_tests or len(grid))
    best = {"threshold": float("inf"), "n_auto": 0, "errors": 0, "ucb": None, "coverage": 0.0}
    for thr in np.sort(grid)[::-1]:
        auto = score >= thr
        n, k = int(auto.sum()), int((~correct[auto]).sum())
        if n < min_n:
            continue
        ucb = clopper_pearson_upper(k, n, level)
        if ucb <= max_error and n > best["n_auto"]:
            best = {"threshold": float(thr), "n_auto": n, "errors": k, "ucb": ucb,
                    "coverage": float(auto.mean())}
    best["level"] = level
    return best


def select_two_thresholds(s1: np.ndarray, s2: np.ndarray, correct: np.ndarray, max_error: float,
                          alpha: float, grid1: np.ndarray, grid2: np.ndarray, min_n: int = 30) -> dict:
    """B yöntemi: iki ayrı eşiğin bütün çiftleri denenir, Bonferroni çift sayısı üzerinden."""
    level = 1 - alpha / (len(grid1) * len(grid2))
    best = {"threshold": (float("inf"), float("inf")), "n_auto": 0, "errors": 0, "ucb": None, "coverage": 0.0}
    for t1 in grid1:
        a1 = s1 >= t1
        for t2 in grid2:
            auto = a1 & (s2 >= t2)
            n = int(auto.sum())
            if n < min_n or n <= best["n_auto"]:
                continue
            k = int((~correct[auto]).sum())
            ucb = clopper_pearson_upper(k, n, level)
            if ucb <= max_error:
                best = {"threshold": (float(t1), float(t2)), "n_auto": n, "errors": k, "ucb": ucb,
                        "coverage": float(auto.mean())}
    best["level"] = level
    return best


def select_class_thresholds(score: np.ndarray, group: np.ndarray, correct: np.ndarray, groups, max_error: float,
                            alpha: float, grid: np.ndarray, min_n: int = 30) -> dict:
    """Tahmin edilen ürün başına ayrı eşik; Bonferroni grup x eşik sayısı üzerinden. Güvence yoksa eşik inf."""
    n_tests = len(grid) * len(groups)
    out = {}
    for g in groups:
        m = group == g
        out[g] = select_threshold(score[m], correct[m], max_error, alpha, grid, min_n, n_tests=n_tests)
        out[g]["coverage_within_group"] = out[g].pop("coverage")
    return out


# ---------------------------------------------------------------- tahmin bileşenleri

def issue_proba_all_products(stage, texts) -> dict:
    """Her ürünün sorun modeli için her kayıt üzerinde olasılıklar: ürün -> (sınıflar, olasılık matrisi)."""
    texts = list(texts)
    return {p: (np.asarray(m.classes_), m.predict_proba(texts)) for p, m in stage.models.items()}


def cascade_predict(prod_proba: np.ndarray, prod_classes, issue_all: dict) -> pd.DataFrame:
    """Kademeli tahmin: önce en olası ürün, sonra o ürünün en olası sorunu."""
    prod_classes = np.asarray(prod_classes)
    pidx = prod_proba.argmax(1)
    prod = prod_classes[pidx]
    issue = np.full(len(prod), OTHER, dtype=object)
    iconf = np.zeros(len(prod))
    imargin = np.zeros(len(prod))
    for p, (cls, P) in issue_all.items():
        m = prod == p
        if m.any():
            issue[m] = cls[P[m].argmax(1)]
            srt = np.sort(P[m], 1)
            iconf[m] = srt[:, -1]
            imargin[m] = srt[:, -1] - (srt[:, -2] if srt.shape[1] > 1 else 0)
    srt = np.sort(prod_proba, 1)
    return pd.DataFrame({"product": prod, "issue": issue, "product_conf": srt[:, -1],
                         "product_margin": srt[:, -1] - srt[:, -2], "issue_conf_raw": iconf,
                         "issue_margin": imargin})


def joint_predict(prod_proba: np.ndarray, prod_classes, issue_all: dict) -> pd.DataFrame:
    """Ortak çözümleme: skor(ürün, sorun) = P(ürün) * P(sorun | ürün); en yüksek ve ikinci çift."""
    prod_classes = list(prod_classes)
    n = len(prod_proba)
    best = np.full(n, -1.0)
    second = np.zeros(n)
    best_p = np.empty(n, dtype=object)
    best_i = np.empty(n, dtype=object)
    for p, (cls, P) in issue_all.items():
        s = prod_proba[:, prod_classes.index(p)][:, None] * P          # n x |sorun(p)|
        top = s.argmax(1)
        top_s = s[np.arange(n), top]
        s2 = np.sort(s, 1)[:, -2] if s.shape[1] > 1 else np.zeros(n)
        better = top_s > best
        # ikinci en iyi: eski en iyi ya da bu ürünün ikinci çifti
        second = np.where(better, np.maximum(best, s2), np.maximum(second, top_s))
        best = np.where(better, top_s, best)
        best_p[better] = p
        best_i[better] = cls[top][better]
    return pd.DataFrame({"product": best_p, "issue": best_i, "joint_score": best, "joint_margin": best - second})


def meta_features(prod_proba: np.ndarray, prod_classes, jp: pd.DataFrame, cp: pd.DataFrame) -> np.ndarray:
    """C2 meta-modeli için özellikler (yalnızca model çıktıları, metin yok)."""
    eps = 1e-6
    ent = -(prod_proba * np.log(prod_proba + eps)).sum(1)
    onehot = (np.asarray(jp["product"])[:, None] == np.asarray(prod_classes)[None, :]).astype(float)
    num = np.column_stack([np.log(jp["joint_score"] + eps), jp["joint_margin"], np.log(cp["product_conf"] + eps),
                           cp["product_margin"], np.log(cp["issue_conf_raw"] + eps), cp["issue_margin"], ent,
                           (jp["product"].to_numpy() == cp["product"].to_numpy()).astype(float)])
    return np.hstack([num, onehot])


@dataclass
class IssueConfCalibrator:
    """B için: her ürünün sorun modelinin kendi güveni, gerçek ürün verildiğinde sorun doğruluğuna göre isotonic."""
    models: dict = field(default_factory=dict)

    def fit(self, product, conf, correct):
        product = np.asarray(product)
        for p in np.unique(product):
            m = product == p
            self.models[p] = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(conf[m], correct[m])
        return self

    def transform(self, product, conf):
        product, out = np.asarray(product), np.zeros(len(conf))
        for p, iso in self.models.items():
            m = product == p
            if m.any():
                out[m] = iso.predict(conf[m])
        return out


@dataclass
class JointDecisionPolicy:
    """Seçilen uçtan uca karar politikası. Model nesneleri .joblib olarak kaydedilir (GitHub'a gitmez)."""
    product_calibrator: object          # predict_proba(temiz metin), classes_
    issue_stage: object                 # two_stage.IssueStage
    method: str
    score_model: object                 # C1: IsotonicRegression; C2: (LogisticRegression, IsotonicRegression)
    threshold: float
    class_thresholds: dict | None = None
    meta: dict = field(default_factory=dict)

    def score(self, prod_proba, jp, cp):
        if self.method == "C1_joint_product":
            return self.score_model.predict(jp["joint_score"].to_numpy())
        if self.method == "C2_joint_meta":
            lr, iso = self.score_model
            return iso.predict(lr.predict_proba(meta_features(prod_proba, self.product_calibrator.classes_,
                                                              jp, cp))[:, 1])
        raise ValueError(self.method)

    def decide_clean(self, texts) -> pd.DataFrame:
        texts = list(texts)
        prod_proba = self.product_calibrator.predict_proba(texts)
        issue_all = issue_proba_all_products(self.issue_stage, texts)
        cp = cascade_predict(prod_proba, self.product_calibrator.classes_, issue_all)
        jp = joint_predict(prod_proba, self.product_calibrator.classes_, issue_all)
        conf = self.score(prod_proba, jp, cp)
        thr = np.full(len(texts), self.threshold)
        if self.class_thresholds is not None:
            thr = jp["product"].map(self.class_thresholds).fillna(np.inf).to_numpy()
        return pd.DataFrame({"product": jp["product"], "issue": jp["issue"], "confidence": conf,
                             "decision": np.where(conf >= thr, AUTO_ROUTE, HUMAN_REVIEW)})

    def decide(self, narratives) -> pd.DataFrame:
        return self.decide_clean([clean_text(t) for t in narratives])

    def save(self, path: str | Path) -> None:
        joblib.dump(self, path)

    @staticmethod
    def load(path: str | Path) -> "JointDecisionPolicy":
        return joblib.load(path)


def fit_meta(X: np.ndarray, correct: np.ndarray):
    lr = LogisticRegression(max_iter=2000, C=1.0).fit(X, correct)
    iso = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(lr.predict_proba(X)[:, 1], correct)
    return lr, iso
