from __future__ import annotations

import re
from calendar import timegm
from datetime import datetime, timezone

import feedparser
from bs4 import BeautifulSoup

from ..models import Item, Source

MAX_ITEMS_PER_FEED = 30


def _clean(html: str, limit: int = 500) -> str:
    text = BeautifulSoup(html or "", "html.parser").get_text(" ", strip=True)
    return re.sub(r"\s+", " ", text)[:limit]


def parse_feed(text: str, source: Source, now: datetime) -> list[Item]:
    feed = feedparser.parse(text)
    items: list[Item] = []
    flt = re.compile(source.title_filter) if source.title_filter else None
    for e in feed.entries[:MAX_ITEMS_PER_FEED]:
        title = re.sub(r"\s+", " ", e.get("title", "")).strip()
        link = e.get("link", "").split("#")[0]
        if not title or not link or (flt and not flt.search(title)):
            continue
        parsed = e.get("published_parsed") or e.get("updated_parsed")
        published = (datetime.fromtimestamp(timegm(parsed), tz=timezone.utc).isoformat()
                     if parsed else None)
        items.append(Item(source_id=source.id, title=title, url=link, published=published,
                          collected_at=now.isoformat(), summary=_clean(e.get("summary", "")),
                          date_inferred=published is None))
    return items


def feed_entry_text(feed_xml: str, url: str) -> str:
    """Texto completo (limpo, sem corte) da entrada do feed cujo endereço canónico é `url`; "" se não houver.
    Serve de texto da fonte quando a página do artigo não abre mas o feed oficial traz o artigo inteiro."""
    from ..dedup import canonical_url

    want = canonical_url(url)
    for e in feedparser.parse(feed_xml).entries:
        if canonical_url(e.get("link", "").split("#")[0]) != want:
            continue
        parts = [c.get("value", "") for c in e.get("content", []) or []] or [e.get("summary", "")]
        best = max(parts, key=len) if parts else ""
        return re.sub(r"\s+", " ", BeautifulSoup(best, "html.parser").get_text(" ", strip=True)).strip()
    return ""
