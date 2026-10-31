"""Ortak test düzeneği. Veri ve modeller yapaydır (gerçek şikâyet metni yok).

Veritabanı: TEST_DATABASE_URL tanımlıysa (CI'da ve yerelde PostgreSQL) o kullanılır, yoksa bellek içi SQLite.
"""
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

PRODUCTS = ["Kredi kartı", "Kredi raporu"]
ISSUES = {"Kredi kartı": ["ücret itirazı", "kart çalındı", "faiz oranı"],
          "Kredi raporu": ["hatalı bilgi", "izinsiz sorgu", "soruşturma sorunu"]}
KEYWORDS = {"ücret itirazı": "aidat ücreti iade", "kart çalındı": "kartım çalındı harcama",
            "faiz oranı": "faiz oranı yükseldi", "hatalı bilgi": "raporda yanlış hesap",
            "izinsiz sorgu": "izinsiz sorgulama yapılmış", "soruşturma sorunu": "itirazım incelenmedi"}


class FakeProductModel:
    """Metinde 'kart' geçiyorsa Kredi kartı, 'rapor' geçiyorsa Kredi raporu; ikisi birden varsa kararsız."""
    classes_ = np.array(PRODUCTS)

    def predict_proba(self, texts):
        rows = []
        for t in texts:
            k, r = "kart" in t, "rapor" in t
            rows.append([0.5, 0.5] if k == r else ([0.95, 0.05] if k else [0.1, 0.9]))
        return np.array(rows)


def toy_corpus():
    rows = []
    for prod, issues in ISSUES.items():
        word = "kart" if prod == "Kredi kartı" else "rapor"
        for iss in issues:
            for i in range(25):
                rows.append({"label": prod, "issue_y": iss, "text": f"{word} {KEYWORDS[iss]} örnek{i % 4} metin"})
    return pd.DataFrame(rows)


@pytest.fixture(scope="session")
def toy_engine():
    from fincomplaint.api.engine import Engine
    from fincomplaint.two_stage import IssueStage

    df = toy_corpus()
    stage = IssueStage().fit(df["text"], df["label"], df["issue_y"], max_features=1000)
    policy = SimpleNamespace(threshold=0.83, calibrated_model=FakeProductModel())
    return Engine(policy, stage, version="test-engine")


@pytest.fixture()
def session_factory():
    from fincomplaint.api.db import init_db, make_session_factory
    from fincomplaint.api.models import Base

    url = os.environ.get("TEST_DATABASE_URL", "sqlite+pysqlite:///:memory:")
    factory = make_session_factory(url)
    Base.metadata.drop_all(factory.kw["bind"])
    init_db(factory)
    yield factory
    Base.metadata.drop_all(factory.kw["bind"])
    factory.kw["bind"].dispose()


@pytest.fixture()
def api(session_factory, toy_engine):
    """TestClient ve her rol için bir kullanıcı tokenı."""
    from fastapi.testclient import TestClient

    from fincomplaint.api.db import create_user
    from fincomplaint.api.main import create_app

    tokens = {}
    with session_factory() as s:
        for name, role in [("giris", "intake"), ("giris2", "intake"), ("uzman", "expert"), ("yonetici", "admin")]:
            _, tokens[name] = create_user(s, name, role)
        s.commit()
    app = create_app(session_factory=session_factory, engine=toy_engine)
    with TestClient(app) as client:
        yield SimpleNamespace(client=client, tokens=tokens,
                              h=lambda name: {"Authorization": f"Bearer {tokens[name]}"})
