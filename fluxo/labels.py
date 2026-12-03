"""Avisos de IA: o mínimo que a lei pede, num só sítio (decisão do proprietário a 03/12/2026).

AI Act, art. 50.º, n.º 4 (aplicável desde 02/08/2026): quem publica texto gerado por IA para informar o público tem
de o dizer, exceto se o texto passou por revisão humana e alguém tem a responsabilidade editorial. As notícias
aprovadas pelo Pedro (pedido de revisão, ``ai.review == "pr"``) não levam aviso; as publicadas sem revisão levam
uma linha curta. As imagens são ilustrações (não «deep fakes»): sem aviso visível; os metadados IPTC ficam
(render.XMP_AI) e deixam a Meta mostrar o seu rótulo.
"""
from __future__ import annotations

from typing import Any

AI_TEXT_NOTE = "Texto gerado com IA"
AI_TEXT_NOTE_LONG = "Texto gerado com IA a partir da fonte indicada."


def ai_text_unreviewed(article: dict[str, Any]) -> bool:
    """Texto escrito com IA e publicado sem a revisão do Pedro (depois de 27/12, reserva incluída)."""
    ai = article.get("ai") or {}
    return bool(ai.get("used")) and ai.get("review") != "pr"
