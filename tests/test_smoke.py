"""Smoke checks: every script compiles, and step 0 prints its help without network, credentials or openeo."""
import py_compile
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
EXCLUDED = {"sandbox", "data", ".venv", "venv"}
SCRIPTS = sorted(p for p in REPO.rglob("*.py") if not EXCLUDED & set(p.relative_to(REPO).parts))


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda p: str(p.relative_to(REPO)))
def test_script_compiles(script: Path) -> None:
    py_compile.compile(str(script), doraise=True)


def test_download_step_prints_help_without_dependencies() -> None:
    result = subprocess.run([sys.executable, str(REPO / "calais_v1" / "telecharger.py"), "--help"],
                            capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    assert "out_dir" in result.stdout
