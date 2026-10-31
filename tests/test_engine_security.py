"""Model yükleme güvenliği ve (varsa) gerçek yerel modellerle entegrasyon testi."""
import json
from pathlib import Path

import joblib
import pytest

from fincomplaint.api.engine import ModelIntegrityError, TextTooShortError, load_engine, verify_and_load

ROOT = Path(__file__).resolve().parents[1]


def _write_models(tmp_path, toy_engine):
    joblib.dump(toy_engine.product_policy.calibrated_model, tmp_path / "x.joblib")   # içerik önemli değil
    from types import SimpleNamespace
    joblib.dump(SimpleNamespace(threshold=0.83, calibrated_model=None), tmp_path / "product_policy.joblib")
    joblib.dump(toy_engine.issue_stage, tmp_path / "issue_stage.joblib")
    from fincomplaint.api.engine import _sha256
    manifest = {"files": {n: _sha256(tmp_path / n) for n in ("product_policy.joblib", "issue_stage.joblib")}}
    (tmp_path / "MANIFEST.json").write_text(json.dumps(manifest))
    return manifest


def test_loads_only_files_matching_manifest(tmp_path, toy_engine):
    manifest = _write_models(tmp_path, toy_engine)
    eng = load_engine(tmp_path)
    assert eng.version.startswith("fc-") and eng.threshold == 0.83
    # manifest'te olmayan dosya
    with pytest.raises(ModelIntegrityError, match="manifest"):
        verify_and_load(tmp_path, "x.joblib", manifest)
    # klasör dışına çıkma denemesi
    with pytest.raises(ModelIntegrityError, match="dışında"):
        verify_and_load(tmp_path, "../x.joblib", {"files": {"../x.joblib": "0" * 64}})


def test_tampered_model_is_refused(tmp_path, toy_engine):
    _write_models(tmp_path, toy_engine)
    with open(tmp_path / "issue_stage.joblib", "ab") as f:
        f.write(b"\x00")
    with pytest.raises(ModelIntegrityError, match="SHA256"):
        load_engine(tmp_path)


def test_missing_manifest_is_refused(tmp_path):
    with pytest.raises(ModelIntegrityError, match="MANIFEST"):
        load_engine(tmp_path)


def test_issue_suggestions_follow_given_product(toy_engine):
    a = toy_engine.suggest_issues("rapor itirazım incelenmedi bir türlü", "Kredi raporu")
    assert a[0]["issue"] == "soruşturma sorunu" and len(a) == 3
    assert a[0]["score"] >= a[1]["score"] >= a[2]["score"]
    with pytest.raises(KeyError):
        toy_engine.suggest_issues("rapor itirazım incelenmedi", "Yok")
    with pytest.raises(TextTooShortError):
        toy_engine.analyze("XXXX XX")


@pytest.mark.skipif(not (ROOT / "models" / "MANIFEST.json").exists(),
                    reason="yerel modeller yok (scripts/export_models.py); CI'da model dosyası bulunmaz")
def test_real_local_models_end_to_end():
    eng = load_engine(ROOT / "models")
    assert len(eng.products) == 9 and eng.threshold == 0.83
    # gerçek müşteri metni değil: elle yazılmış kısa örnek
    a = eng.analyze("I found an account on my credit report that is not mine and the bureau did not fix it.")
    assert a["product"] in eng.products and len(a["issue_suggestions"]) == 3
    assert all(s["issue"] in eng.issue_classes(a["product"]) for s in a["issue_suggestions"])
