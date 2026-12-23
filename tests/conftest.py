import os
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).parent / "fixtures"
# Termos reais, só quando o segredo chega aos testes; os testes usam sempre valores inventados.
TERMOS_REAIS = os.environ.get("EXCLUDED_KEYWORDS", "")


@pytest.fixture(autouse=True)
def private_values(monkeypatch):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setenv("EXCLUDED_KEYWORDS", "ENTEX;Entidade de Exemplo")
    monkeypatch.setenv("REVIEW_EMAIL_CC", "copia@exemplo.pt")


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
