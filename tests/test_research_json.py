"""Model İzleme ekranının statik JSON'u raporlardan üretilir ve güncel olmalıdır."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "frontend" / "src" / "content" / "research-results.json"


def test_research_json_is_up_to_date_with_reports():
    r = subprocess.run([sys.executable, "scripts/build_research_json.py", "--check"], cwd=ROOT,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_research_json_keeps_scientific_scope():
    d = json.loads(OUT.read_text(encoding="utf-8"))
    assert d["kind"] == "OFFLINE_EXPERIMENT" and d["schema_version"] == 1
    assert d["product_policy"]["threshold"] == 0.83 and d["product_policy"]["target_error"] == 0.05
    assert "Yalnızca ürün" in d["product_policy"]["scope"]
    assert "kalibre olasılık değildir" in d["issue_suggestions"]["scope"]
    # Aşama 4: %5 ortak hedef hiçbir yöntemle sağlanamadı
    assert d["phase4_joint_target"]["achieved"] is False
    assert all(not s["threshold_found"] for s in d["phase4_joint_target"]["selection_val_B"])
    assert d["recalibration_experiment"]["used_in_backend"] is False
    assert [r["year"] for r in d["product_policy"]["by_year"]] == ["2022", "2023", "2024", "2025"]
    for src in d["sources"]:
        assert (ROOT / src["path"]).is_file()


def test_frontend_sources_are_not_gitignored():
    """Kök .gitignore'daki data/ kuralı bir kez frontend kaynaklarını dışarıda bırakmıştı; tekrarlanmasın."""
    files = [p.relative_to(ROOT).as_posix() for p in (ROOT / "frontend" / "src").rglob("*") if p.is_file()]
    r = subprocess.run(["git", "check-ignore", "--no-index", *files], cwd=ROOT, capture_output=True, text=True)
    if r.returncode == 128:
        import pytest
        pytest.skip("git deposu değil")
    assert r.stdout.strip() == "", f"frontend/src altında gitignore'a takılan dosyalar: {r.stdout}"
