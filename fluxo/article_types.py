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


def classify_text(title: str, text: str, editorial: dict[str, Any]) -> str:
    """Tipo a partir de um título e de um texto. Primeiro pelo título; só depois pelo texto todo.

    A ordem vem de `article_types.order` e é intencional: a atualização de tarifas da ERSE é ao mesmo
    tempo regulatória e de serviço ao consumidor, e o roteiro trata-a como serviço (§9.3 F), por isso
    `servico` é avaliado antes de `regulacao`.

    Os tipos em `title_only` nunca se decidem pelo texto: uma declaração feita «numa conferência» não torna
    evento uma notícia sobre importações de eletricidade (peça de 28/12/2026).

    Os termos em inglês (`title_en`) contam só no título, que é o que as fontes europeias trazem.
    """
    pats = _patterns(editorial)
    title_en = editorial.get("article_types", {}).get("title_en", {})
    for name, regexes in pats:
        if any(r.search(title) for r in regexes) or any(re.search(p, title, re.I) for p in title_en.get(name, [])):
            return name
    haystack = "\n".join([title, text])
    title_only = set(editorial.get("article_types", {}).get("title_only", []))
    for name, regexes in pats:
        if name in title_only:
            continue
        if any(r.search(haystack) for r in regexes):
            return name
    return FACTUAL


def classify(draft, editorial: dict[str, Any]) -> str:
    """Tipo da peça escrita. É este o valor que vale — o previsto só serviu para escolher a estrutura."""
    return classify_text(draft.title, "\n".join([draft.lead, draft.body]), editorial)


def structure(tipo: str, editorial: dict[str, Any]) -> str:
    """Secções que o corpo tem de ter, para este tipo (§9.3).

    Sem entrada para o tipo, devolve a estrutura geral: é o comportamento anterior a 22/12/2026, quando
    todas as peças levavam a mesma, que era o que a auditoria apontava.
    """
    cfg = editorial.get("article_types", {}).get("structures", {})
    return cfg.get(tipo) or cfg.get("factual") or '"## O que aconteceu" e "## Contexto".'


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
