"""Doğruluk dışındaki ölçütler: kalibrasyon (ECE) ve seçici sınıflandırma (kapsam)."""
from __future__ import annotations

import numpy as np


def expected_calibration_error(confidence: np.ndarray, correct: np.ndarray, bins: int = 15) -> float:
    """Model %80 eminim dediğinde gerçekten %80 doğru mu? Farkların ağırlıklı ortalaması."""
    edges = np.linspace(0, 1, bins + 1)
    ece = 0.0
    for lo, hi in zip(edges[:-1], edges[1:]):
        mask = (confidence > lo) & (confidence <= hi)
        if mask.any():
            ece += mask.mean() * abs(correct[mask].mean() - confidence[mask].mean())
    return float(ece)


def threshold_for_error(confidence: np.ndarray, correct: np.ndarray, max_error: float) -> float:
    """Doğrulama kümesinde, eşiğin üstündeki kayıtlarda hata <= max_error olan en düşük eşik."""
    order = np.argsort(-confidence)
    conf, corr = confidence[order], correct[order]
    errors = np.cumsum(~corr) / np.arange(1, len(corr) + 1)
    ok = np.where(errors <= max_error)[0]
    return float(conf[ok[-1]]) if len(ok) else 1.0


def coverage_at(confidence: np.ndarray, correct: np.ndarray, threshold: float) -> dict:
    """Eşiğin üstü otomatik yönlendirilir, altı uzmana gider."""
    auto = confidence >= threshold
    return {
        "threshold": threshold,
        "coverage": float(auto.mean()),
        "auto_error": float((~correct[auto]).mean()) if auto.any() else None,
        "to_expert": float(1 - auto.mean()),
    }


def threshold_ucb(confidence: np.ndarray, correct: np.ndarray, max_error: float,
                  alpha: float = 0.05, grid: np.ndarray | None = None, min_n: int = 1) -> float:
    """Temkinli eşik: otomatik kısımdaki hatanın üst güven sınırı (Clopper-Pearson) <= max_error olan en düşük eşik.

    Izgaradaki her eşik ayrı bir test olduğundan Bonferroni düzeltmesi yapılır (her biri alpha / ızgara boyu);
    böylece seçilen eşiğin gerçek hatasının max_error'ı aşma olasılığı en fazla alpha olur
    (doğrulama ile yeni veri aynı dağılımdan geliyorsa; zaman kayması bu varsayımı zayıflatır).
    """
    from scipy.stats import beta

    grid = np.round(np.arange(0.99, 0.0, -0.01), 2) if grid is None else np.asarray(grid)
    level = 1 - alpha / len(grid)
    chosen = 1.0
    for thr in grid:
        auto = confidence >= thr
        n, k = int(auto.sum()), int((~correct[auto]).sum())
        if n < min_n:
            continue
        upper = 1.0 if k == n else float(beta.ppf(level, k + 1, n - k))
        if upper <= max_error:
            chosen = min(chosen, float(thr))
    return chosen


def class_thresholds_ucb(confidence: np.ndarray, pred: np.ndarray, correct: np.ndarray, n_classes: int,
                         max_error: float, alpha: float = 0.05, grid: np.ndarray | None = None,
                         min_n: int = 30) -> np.ndarray:
    """Deneysel: tahmin edilen her sınıf için ayrı temkinli eşik.

    Sınıf c için eşik, c olarak tahmin edilip eşiği geçen doğrulama kayıtlarında hatanın Clopper-Pearson üst
    sınırının <= max_error olduğu en düşük değerdir. Bonferroni düzeltmesi sınıf × eşik testlerinin tamamına
    uygulanır. Eşiği geçen kayıt sayısı min_n'den azsa o eşik kabul edilmez; hiçbir eşik uygun değilse sınıfın
    eşiği 1,0 olur (o sınıf hiç otomatik yönlendirilmez). Böylece az örnekli sınıflarda yanlış güven oluşmaz.
    """
    from scipy.stats import beta

    grid = np.round(np.arange(0.99, 0.0, -0.01), 2) if grid is None else np.asarray(grid)
    level = 1 - alpha / (len(grid) * n_classes)
    out = np.ones(n_classes)
    for c in range(n_classes):
        is_c = pred == c
        for thr in grid:
            auto = is_c & (confidence >= thr)
            n, k = int(auto.sum()), int((~correct[auto]).sum())
            if n < min_n:
                continue
            upper = 1.0 if k == n else float(beta.ppf(level, k + 1, n - k))
            if upper <= max_error:
                out[c] = min(out[c], float(thr))
    return out


def class_thresholds_empirical(confidence: np.ndarray, pred: np.ndarray, correct: np.ndarray, n_classes: int,
                               max_error: float) -> np.ndarray:
    """Karşılaştırma için güvencesiz sürüm: her sınıfta gözlenen hata <= max_error olan en düşük eşik."""
    out = np.ones(n_classes)
    for c in range(n_classes):
        is_c = pred == c
        if is_c.any():
            out[c] = threshold_for_error(confidence[is_c], correct[is_c], max_error)
    return out
