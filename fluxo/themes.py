"""Lugares das manchetes diárias: só Portugal e UE (decisão do proprietário a 03/12/2026).

Seis lugares, por esta ordem (n = posição + 1 nas ligações «Escolher»):
Energia · Portugal (2), Energia · UE (2), Economia da energia · Portugal, Economia da energia · UE.

Assunto: *energia* (termos de energia) ou *economia* — camada B, economia que mexe com a energia (inflação,
juros, câmbio, PIB, produção industrial…), à frente da camada A, economia em geral. Geografia: scoring.geography
(fonte portuguesa ou europeia, ou termos em palavra inteira); o que não é PT nem UE não entra.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .models import Item, Source
from .scoring import _hits, _norm, energy_terms, excluded, geography

THEMES: dict[str, str] = {
    "energia-pt": "Energia · Portugal",
    "energia-ue": "Energia · UE",
    "economia-pt": "Economia da energia · Portugal",
    "economia-ue": "Economia da energia · UE",
}
DEFAULT_SLOTS = ["energia-pt", "energia-pt", "energia-ue", "energia-ue", "economia-pt", "economia-ue"]


def slots(editorial: dict[str, Any]) -> list[str]:
    """Tema de cada lugar, pela ordem do email (config: suggestions.slots)."""
    return list(editorial.get("suggestions", {}).get("slots") or DEFAULT_SLOTS)


@dataclass(frozen=True)
class Theme:
    subject: str            # energia | economia
    geo: str                # pt | ue
    layer: str | None = None  # economia: B (ligada à energia) ou A (geral)

    @property
    def key(self) -> str:
        return f"{self.subject}-{self.geo}"


def classify(item: Item, source: Source, editorial: dict[str, Any]) -> Theme | None:
    """Tema do item, ou None (fora de PT/UE, sem energia nem economia, tema excluído, aviso sem texto)."""
    raw = f"{item.title} {item.summary}"
    if excluded(raw, editorial.get("excluded_keywords", [])):
        return None
    if any(re.search(p, item.title, flags=re.IGNORECASE) for p in editorial.get("excluded_title_patterns", [])):
        return None
    if source.id in editorial.get("suggestions", {}).get("exclude_sources", []):
        return None
    geo = geography(item, source, editorial)
    if geo is None:
        return None
    text = _norm(raw)
    if _hits(text, energy_terms(editorial)):
        return Theme("energia", geo)
    sug = editorial.get("suggestions", {})
    if _hits(text, sug.get("economy_b_keywords", [])):
        return Theme("economia", geo, "B")
    if _hits(text, sug.get("economy_a_keywords", [])):
        return Theme("economia", geo, "A")
    return None
