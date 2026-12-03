"""Pontuação editorial (0–100) com condições de bloqueio que nenhuma pontuação compensa."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from .dedup import strip_accents
from .models import Item, Source
from .store import parse_iso

EU_SOURCES = ("eurostat", "ecb", "eib", "gie")


@dataclass
class Score:
    total: float
    parts: dict[str, float]
    category: str | None
    blocked: list[str] = field(default_factory=list)
    decision: str = "rejeitar"     # candidato | rever | rejeitar


def _norm(text: str) -> str:
    return " " + strip_accents(text.lower()) + " "


def _hits(text: str, keywords: list[str]) -> int:
    return sum(1 for k in keywords if strip_accents(k.lower()) in text)


def excluded(text: str, keywords: list[str]) -> bool:
    """Palavra ou expressão inteira (sem acentos, minúsculas): «ENSE» não apanha «licensed»."""
    norm = strip_accents(text.lower())
    return any(re.search(rf"\b{re.escape(strip_accents(k.lower()))}\b", norm) for k in keywords)


def _starts_word(text: str, keywords: list[str]) -> int:
    """Termos que começam uma palavra (sem acentos, minúsculas): «porto» apanha «portos», mas não «transporte»;
    «europ» apanha «europeia»/«European». Nunca a meio de uma palavra («ue» em «fuel», «ren» em «different»)."""
    norm = strip_accents(text.lower())
    return sum(1 for k in keywords if re.search(rf"(?<!\w){re.escape(strip_accents(k.lower()).strip())}", norm))


def _acronyms(text: str, acronyms: list[str]) -> int:
    """Siglas em maiúsculas e como palavra inteira: «UE», «EU», «REN» (não o pronome «eu» nem «renewable»)."""
    return sum(1 for a in acronyms if re.search(rf"(?<![\w-]){re.escape(a)}(?![\w-])", text))


def geography(item: Item, source: Source, editorial: dict[str, Any]) -> str | None:
    """«pt», «ue» ou None (fora de Portugal e da UE). Fonte portuguesa ou europeia, ou termos no título/resumo."""
    geo_cfg = editorial["geo"]
    raw = f"{item.title} {item.summary}"
    if source.geo == "pt" or source.lang == "pt" or _starts_word(raw, geo_cfg["pt_keywords"]) \
            or _acronyms(raw, geo_cfg.get("pt_acronyms", [])):
        return "pt"
    if source.geo == "ue" or source.id.startswith(EU_SOURCES) or _starts_word(raw, geo_cfg["eu_keywords"]) \
            or _acronyms(raw, geo_cfg.get("eu_acronyms", [])):
        return "ue"
    return None


def categorise(text: str, editorial: dict[str, Any]) -> tuple[str | None, int]:
    best, best_hits = None, 0
    for cid, cat in editorial["categories"].items():
        h = _hits(text, cat["keywords"])
        if h > best_hits:
            best, best_hits = cid, h
    return best, best_hits


def energy_terms(editorial: dict[str, Any]) -> list[str]:
    """Termos que provam relação com energia: as categorias marcadas «energy: true» e a lista energy_keywords.
    As categorias genéricas (economia, regulação, dados) classificam, mas não provam que o tema é energia."""
    terms = list(editorial.get("energy_keywords", []))
    for cat in editorial["categories"].values():
        if cat.get("energy"):
            terms += cat["keywords"]
    return terms


def score(item: Item, source: Source, editorial: dict[str, Any], now: datetime, theme=None) -> Score:
    """theme (themes.Theme): com um tema de economia, a parte «energia» passa a medir a ligação à economia da
    energia (camada B = peso total; A = um terço) e não há bloqueio «sem relação com energia»."""
    sc = editorial["scoring"]
    w = sc["weights"]
    text = _norm(f"{item.title} {item.summary}")
    blocked: list[str] = []
    if not item.url:
        blocked.append("sem URL da fonte")
    if len(item.title.strip()) < sc.get("min_title_chars", 20):
        blocked.append("título insuficiente")
    if not source.enabled or source.method in {"tool", "manual"}:
        blocked.append("fonte não elegível")
    if excluded(f"{item.title} {item.summary}", editorial.get("excluded_keywords", [])):
        blocked.append("tema excluído")

    category, _ = categorise(text, editorial)
    hits = _hits(text, energy_terms(editorial))
    energia = w["energia"] if hits >= 2 else (w["energia"] * 2 / 3 if hits == 1 else 0)
    economy = theme is not None and getattr(theme, "subject", "") == "economia"
    if economy:
        energia = w["energia"] if theme.layer == "B" else round(w["energia"] / 3)

    credibilidade = min(source.tier, w["credibilidade"])

    ts = parse_iso(item.published) or parse_iso(item.collected_at)
    age_h = (now - ts).total_seconds() / 3600 if ts else 10**6
    novidade = 0
    for max_h, pts in sc["freshness_hours"]:
        if age_h <= max_h:
            novidade = pts
            break

    geo = geography(item, source, editorial)
    geografia = w["geografia"] if geo == "pt" else (round(w["geografia"] * 2 / 3) if geo == "ue" else 0)
    if geo is None and editorial.get("policy", {}).get("require_pt_eu"):
        blocked.append("fora de Portugal e da UE")
    for pattern in editorial.get("excluded_title_patterns", []):
        if re.search(pattern, item.title, flags=re.IGNORECASE):
            blocked.append("aviso de atualização de dados")
            break

    verificabilidade = w["verificabilidade"] if not item.date_inferred else w["verificabilidade"] / 2

    parts = {"energia": energia, "credibilidade": credibilidade, "novidade": novidade,
             "geografia": geografia, "verificabilidade": verificabilidade}
    total = sum(parts.values())
    if category and category not in editorial.get("core_categories", []) and not economy:
        total -= editorial.get("non_core_penalty", 0)
    if hits == 0 and not economy:
        blocked.append("sem relação com energia")

    th = sc["thresholds"]
    if blocked or total < th["review"]:
        decision = "rejeitar"
    elif total >= th["publish"]:
        decision = "candidato"
    else:
        decision = "rever"
    return Score(total=round(total, 1), parts=parts, category=category, blocked=blocked, decision=decision)
