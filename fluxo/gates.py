"""Portas de admissibilidade: o que merece ser proposto, antes de ordenar ou pontuar.

Linha editorial v3 (03/12/2026), secção 5.4. A pontuação, a facilidade de recolha e os lugares disponíveis não
justificam assuntos fracos: uma proposta que falhe uma porta não é apresentada, e o lugar fica vazio com o motivo.

Nesta fase só existe título, resumo, fonte e tamanho do texto da fonte — não há leitura do documento. Por isso as
portas aqui aplicadas são as que se decidem com esse material:

  Porta 1 (âmbito)     FORA-ÂMBITO    total mundial sem foco em PT/UE; tema secundário sem consequência material
  Porta 2 (novidade)   SEM-NOVIDADE   nota metodológica ou explicador: não há facto novo
  Porta 3 (evidência)  SEM-EVIDÊNCIA  texto da fonte insuficiente para verificar a peça

As portas 4 (interpretação) e 5 (apresentação) decidem-se na redação e no briefing visual, não na seleção.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .models import Item, Source
from .scoring import EU_SOURCES, _acronyms, _starts_word


@dataclass(frozen=True)
class Verdict:
    ok: bool
    codes: tuple[str, ...] = ()
    reason: str = ""

    @property
    def determinant(self) -> str | None:
        """O código que decide (o primeiro); os restantes ficam registados."""
        return self.codes[0] if self.codes else None


def _matches(text: str, patterns: list[str]) -> bool:
    return any(re.search(p, text, flags=re.IGNORECASE) for p in patterns if str(p).strip())


def geo_focus(item: Item, source: Source, editorial: dict[str, Any]) -> bool:
    """A informação é *sobre* Portugal ou a UE, não apenas os menciona.

    Uma instituição do território estabelece o foco. Fora disso, exige-se o território no título ou pelo menos duas
    marcas no título e no resumo: um total mundial não se torna notícia europeia com uma frase acrescentada."""
    if source.geo in ("pt", "ue") or source.lang == "pt" or source.id.startswith(EU_SOURCES):
        return True
    geo = editorial["geo"]
    keywords = list(geo.get("pt_keywords", [])) + list(geo.get("eu_keywords", []))
    acronyms = list(geo.get("pt_acronyms", [])) + list(geo.get("eu_acronyms", []))
    in_title = _starts_word(item.title, keywords) + _acronyms(item.title, acronyms)
    if in_title:
        return True
    raw = f"{item.title} {item.summary}"
    return (_starts_word(raw, keywords) + _acronyms(raw, acronyms)) >= 2


def admissible(item: Item, source: Source, editorial: dict[str, Any],
               text_chars: int | None = None, theme: Any = None) -> Verdict:
    """Verdicto de admissibilidade. `text_chars` só é verificado quando já foi medido."""
    sug = editorial.get("suggestions", {})
    title, raw = item.title, f"{item.title} {item.summary}"
    codes: list[str] = []
    reasons: list[str] = []

    if _matches(raw, sug.get("global_scope_patterns", [])) and not geo_focus(item, source, editorial):
        codes.append("FORA-ÂMBITO")
        reasons.append("âmbito mundial sem resultado específico sobre Portugal ou a UE")

    if _matches(title, sug.get("secondary_title_patterns", [])) \
            and not _matches(raw, sug.get("material_markers", [])):
        codes.append("FORA-ÂMBITO")
        reasons.append("tema secundário (evento, nota institucional ou reorganização) sem consequência material descrita")

    # Economia geral (camada A) não preenche lugares: a ligação à energia tem de estar no conteúdo e na evidência,
    # e um item da camada A é, por construção, um item sem termos de energia (decisão do proprietário, 03/12/2026).
    if theme is not None and getattr(theme, "layer", None) == "A" and sug.get("economy_a_fills_slots") is False:
        codes.append("FORA-ÂMBITO")
        reasons.append("economia geral sem mecanismo energético documentado")

    if _matches(title, sug.get("explainer_title_patterns", [])):
        codes.append("SEM-NOVIDADE")
        reasons.append("nota metodológica ou explicador: não identifica um facto novo")

    if text_chars is not None and text_chars < sug.get("min_source_chars", 600):
        codes.append("SEM-EVIDÊNCIA")
        reasons.append(f"texto da fonte insuficiente ({text_chars} caracteres)")

    if not codes:
        return Verdict(True)
    return Verdict(False, tuple(dict.fromkeys(codes)), "; ".join(reasons))
