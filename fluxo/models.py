from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Source:
    id: str
    name: str
    institution: str
    url: str
    method: str
    bee_number: int | None = None
    extra: bool = False
    group: str = ""
    tier: int = 15
    lang: str = "en"
    enabled: bool = True
    feeds: list[str] = field(default_factory=list)
    listing_url: str | None = None
    link_pattern: str | None = None
    exclude_pattern: str | None = None
    title_filter: str | None = None
    date_in_url: bool = False
    mode: str | None = None
    frequency: str = ""
    licence: str = ""
    verified: str = ""
    notes: str = ""
    duplicate_of: str | None = None
    geo: str | None = None        # "pt" | "ue": instituição portuguesa ou europeia (manchetes PT/UE, 03/12/2026)

    @property
    def collectable(self) -> bool:
        return self.enabled and self.method in {"rss", "html", "json"}


@dataclass
class Item:
    source_id: str
    title: str
    url: str
    published: str | None = None        # ISO 8601; None quando a fonte não indica
    collected_at: str = ""
    summary: str = ""
    date_inferred: bool = False         # True quando a data é a da 1.ª deteção
    id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Item":
        known = {k: d[k] for k in cls.__dataclass_fields__ if k in d}
        return cls(**known)


@dataclass
class Draft:
    """Artigo pronto a validar (notícia redigida ou peça de dados)."""
    kind: str                     # "noticia" | "dados"
    title: str
    lead: str
    body: str                     # Markdown
    category: str
    # Tipo editorial (roteiro, §9.3; ver fluxo/article_types.py). Decide a estrutura e, por
    # policy.always_review_types, se a peça exige revisão humana seja qual for a data (§9.5).
    article_type: str = ""
    key_points: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    sources: list[dict[str, str]] = field(default_factory=list)   # {name, url, date}
    facts: list[dict[str, str]] = field(default_factory=list)     # {claim, evidence}
    ai: dict[str, Any] = field(default_factory=lambda: {"used": False})
    score: float | None = None
    event_date: str | None = None
    period: str | None = None     # período de referência dos dados ("novembro de 2026", "2024"): distingue
                                  # uma nova divulgação da mesma série de uma repetição do mesmo facto
    data_status: str | None = None  # observado | provisório | estimativa | revisto | definitivo | previsão |
                                    # cenário | meta — nunca intercambiáveis (linha editorial, secção 7)
    # Ficha da proposta, parte que só se conhece depois de ler o documento (linha editorial, secção 11).
    change: str | None = None          # novo período | revisão de dados | nova fase | desenvolvimento posterior
    comparison: str | None = None      # a comparação que muda a interpretação
    not_concluded: str | None = None   # o que a evidência não permite concluir
    difference: str | None = None      # diferença face ao que já foi publicado
    open_question: str | None = None   # o que fica em aberto, para a agenda de acompanhamento
    visual_pending: bool = False       # a peça pedia um visual de dados que não foi possível construir: não é
                                       # «pronta para os dois canais» (linha editorial, secção 10)
    chart: str | None = None      # caminho relativo de um gráfico gerado
    visual: dict[str, Any] | None = None   # especificação do visual informativo (fluxo/visuals.py): valores
                                           # verificados, unidade, universo, período e fonte — nunca uma imagem
    image: str | None = None      # imagem de topo gerada por IA (caminho relativo a content/)
    slug: str = ""
