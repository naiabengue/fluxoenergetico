"""Texto da fonte para redigir e validar: a página do artigo ou, se não abrir (ou vier curta), o texto completo
que o feed oficial da mesma fonte publica. Só canais oficiais; o robô identifica-se e respeita o robots.txt."""
from __future__ import annotations

from .collect.rss import feed_entry_text
from .extract import extract_text
from .models import Source

MIN_SOURCE_CHARS = 600


def source_text(fetcher, source: Source, url: str, min_chars: int = MIN_SOURCE_CHARS) -> str:
    resp = fetcher.get(url)
    text = extract_text(resp) if resp else ""
    if len(text) >= min_chars or source.method != "rss":
        return text
    for feed in source.feeds or []:
        r = fetcher.get(feed)
        if r is None:
            continue
        alt = feed_entry_text(r.text, url)
        if len(alt) > len(text):
            text = alt
    return text
