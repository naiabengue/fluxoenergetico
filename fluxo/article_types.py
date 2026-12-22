"""Tipo editorial da peça (roteiro de reposicionamento, §9.3).

O tipo decide duas coisas: a estrutura que a peça deve ter e, através de `policy.always_review_types`,
se exige revisão humana independentemente da data (§9.5). É o campo que permite substituir
`policy.review_email_until` — uma data — por uma regra por classe de peça.

A classificação é deterministica e sai da configuração, não do modelo de linguagem: o que decide se uma
peça publica sem revisão humana não pode depender de uma geração.
"""
from __future__ import annotations

import re
from typing import Any

FACTUAL = "factual"


def _patterns(editorial: dict[str, Any]) -> list[tuple[str, list[re.Pattern]]]:
    cfg = editorial.get("article_types", {})
    out = []
    for name in cfg.get("order", []):
        out.append((name, [re.compile(p, re.I) for p in cfg.get(name, [])]))
    return out


def classify(draft, editorial: dict[str, Any]) -> str:
    """Tipo da peça. Primeiro pelo título; se o título nada disser, pelo texto todo. Sobra `factual`.

    A ordem vem de `article_types.order` e é intencional: a atualização de tarifas da ERSE é ao mesmo
    tempo regulatória e de serviço ao consumidor, e o roteiro trata-a como serviço (§9.3 F), por isso
    `servico` é avaliado antes de `regulacao`.
    """
    pats = _patterns(editorial)
    for haystack in (draft.title, "\n".join([draft.title, draft.lead, draft.body])):
        for name, regexes in pats:
            if any(r.search(haystack) for r in regexes):
                return name
    return FACTUAL


def always_review(editorial: dict[str, Any], draft) -> str | None:
    """Motivo pelo qual esta peça exige revisão humana, ou None (§9.5).

    Vale mesmo depois de `review_email_until` e mesmo com `auto_publish_news`: é o limite que o
    proprietário acatou a 21/12/2026, não uma preferência de calendário.
    """
    if draft is None:
        return None
    policy = editorial.get("policy", {})
    tipo = getattr(draft, "article_type", "") or ""
    if tipo in set(policy.get("always_review_types", [])):
        return f"tipo «{tipo}»"
    texto = "\n".join([draft.title, draft.lead, draft.body])
    for pat in policy.get("always_review_patterns", []):
        if re.search(pat, texto, re.I):
            return f"padrão «{pat}»"
    return None
