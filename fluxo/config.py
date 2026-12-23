from __future__ import annotations

import os
import re
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any, Mapping

import yaml

from .models import Source


@dataclass
class Config:
    root: Path
    site: dict[str, Any]
    editorial: dict[str, Any]
    sources: list[Source]

    def source(self, source_id: str) -> Source:
        for s in self.sources:
            if s.id == source_id:
                return s
        raise KeyError(source_id)


def _read_yaml(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def _make_source(raw: dict[str, Any], defaults: dict[str, Any]) -> Source:
    data = {**defaults, **raw}
    data["bee_number"] = data.pop("bee", None)
    allowed = {f.name for f in fields(Source)}
    return Source(**{k: v for k, v in data.items() if k in allowed})


def _add_private(editorial: dict[str, Any], env: Mapping[str, str]) -> dict[str, Any]:
    """Junta à configuração os valores que não podem estar num repositório público (decisão de 23/12/2026):
    EXCLUDED_KEYWORDS (termos separados por «;» ou mudança de linha) e REVIEW_EMAIL_CC (endereços por vírgula)."""
    termos = [t.strip() for t in re.split(r"[;\n]", env.get("EXCLUDED_KEYWORDS") or "") if t.strip()]
    copias = [a.strip() for a in (env.get("REVIEW_EMAIL_CC") or "").split(",") if a.strip()]
    if termos:
        editorial["excluded_keywords"] = [*(editorial.get("excluded_keywords") or []), *termos]
    if copias:
        policy = editorial.setdefault("policy", {})
        policy["review_email_cc"] = [*(policy.get("review_email_cc") or []), *copias]
    return editorial


def require_exclusions(cfg: Config, env: Mapping[str, str] | None = None) -> None:
    """No GitHub Actions, para antes de escolher notícias se a lista de exclusões não chegou: sem ela, entravam
    itens que nunca podem ser notícia e nada o assinalava. Fora do Actions (testes, uso local) não se aplica."""
    env = os.environ if env is None else env
    if env.get("GITHUB_ACTIONS") == "true" and not cfg.editorial.get("excluded_keywords"):
        raise SystemExit("Falta o segredo EXCLUDED_KEYWORDS (docs/MANUAL.md, 1.3): nada foi recolhido nem redigido.")


def load_config(root: Path | str) -> Config:
    root = Path(root)
    cfg_dir = root / "config"
    raw_sources = _read_yaml(cfg_dir / "sources.yaml")
    defaults = raw_sources.get("defaults", {})
    sources = [_make_source(s, defaults) for s in raw_sources.get("sources", [])]
    ids = [s.id for s in sources]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        raise ValueError(f"ids de fonte repetidos: {sorted(dupes)}")
    return Config(root=root,
                  site=_read_yaml(cfg_dir / "site.yaml"),
                  editorial=_add_private(_read_yaml(cfg_dir / "editorial.yaml"), os.environ),
                  sources=sources)
