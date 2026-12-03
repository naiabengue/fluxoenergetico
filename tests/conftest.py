import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def project(tmp_path):
    """Cópia mínima do projeto (config + templates) numa pasta temporária."""
    shutil.copytree(ROOT / "config", tmp_path / "config")
    (tmp_path / "content" / "articles").mkdir(parents=True)
    (tmp_path / "data").mkdir()
    return tmp_path


@pytest.fixture
def fixtures():
    return FIXTURES


def legacy_daily(root: Path) -> None:
    """Modo antigo do diário (redige a notícia do dia sozinho): policy.daily_suggestions: false.
    Desde 03/12/2026 o diário não redige notícias; o Pedro escolhe-as no email das manchetes."""
    p = Path(root) / "config" / "editorial.yaml"
    text = p.read_text(encoding="utf-8")
    assert "daily_suggestions: true" in text
    p.write_text(text.replace("daily_suggestions: true", "daily_suggestions: false"), encoding="utf-8")


@pytest.fixture
def legacy(project):
    legacy_daily(project)
    return project
