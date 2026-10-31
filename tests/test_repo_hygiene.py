"""Depoya model, veri veya büyük dosya girmesini engeller (CI'da da çalışır)."""
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def tracked_files():
    try:
        out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    except (FileNotFoundError, subprocess.CalledProcessError):
        pytest.skip("git deposu değil")
    return [ROOT / f for f in out.splitlines()]


def test_no_model_or_data_files_tracked():
    bad = [p.name for p in tracked_files() if p.suffix in {".joblib", ".pkl", ".parquet", ".zip", ".gz"}]
    assert bad == []


def test_no_large_files_tracked():
    big = [str(p) for p in tracked_files() if p.exists() and p.stat().st_size > 2_000_000]
    assert big == []


def test_raw_examples_not_tracked():
    assert not any(p.name == "examples.md" for p in tracked_files())
    assert not any(p.name.endswith("_local.md") for p in tracked_files())   # metin alıntılı yerel raporlar
