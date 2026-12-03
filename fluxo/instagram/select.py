from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any


def pick_for_week(articles: list[dict[str, Any]], now: datetime, n: int = 2, days: int = 7,
                  already_posted: set[str] | None = None) -> list[dict[str, Any]]:
    """Os n artigos mais bem pontuados dos últimos `days` dias que ainda não foram ao Instagram."""
    posted = already_posted or set()
    since = now.date() - timedelta(days=days)
    pool = []
    for a in articles:
        try:
            d = date.fromisoformat(str(a.get("date", ""))[:10])
        except ValueError:
            continue
        if d >= since and a.get("slug") not in posted:
            pool.append(a)
    pool.sort(key=lambda a: (a.get("score") if a.get("score") is not None else 80, str(a.get("date"))), reverse=True)
    return pool[:n]


def recovery_picks(articles: list[dict[str, Any]], today: date, posted: set[str], days: int = 3,
                   limit: int = 2) -> list[dict[str, Any]]:
    """Recuperação das 9h40 (03/12/2026): só artigos já publicados no site (aprovados por ti, publicados depois da
    tua escolha, ou peças de dados) dos últimos `days` dias que ainda não foram ao Instagram, do mais antigo para o
    mais recente. Nunca escolhe por pontuação nem uma notícia por publicar."""
    since = today - timedelta(days=days - 1)
    pool = []
    for a in articles:
        try:
            d = date.fromisoformat(str(a.get("date", ""))[:10])
        except ValueError:
            continue
        if since <= d <= today and a.get("slug") not in posted:
            pool.append(a)
    pool.sort(key=lambda a: (str(a.get("datetime") or a.get("date")), a.get("slug", "")))
    return pool[:limit]
