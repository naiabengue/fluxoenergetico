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


RE_HREF = re.compile(r"""<a\s[^>]*href=["']([^"']+)["']""", re.I)
RE_US_DATE = re.compile(r"(\d{2})/(\d{2})/(\d{4})\s*-\s*(\d{2}):(\d{2})")


def _title_and_link(entry, base: str) -> tuple[str, str]:
    """Título e ligação limpos. Alguns feeds (ACER, Drupal) põem um <a href> dentro do título e o mesmo HTML,
    codificado, na ligação: fica o texto do título e o href, completado com o endereço da fonte."""
    from urllib.parse import unquote, urljoin

    raw_title, link = entry.get("title", ""), entry.get("link", "")
    href = None
    if "<" in raw_title:
        m = RE_HREF.search(raw_title)
        href = m.group(1) if m else None
        raw_title = BeautifulSoup(raw_title, "html.parser").get_text(" ", strip=True)
    if "<a" in unquote(link):
        m = RE_HREF.search(unquote(link))
        link = m.group(1) if m else (href or "")
    elif not link and href:
        link = href
    if link and not link.startswith("http"):
        link = urljoin(base, link)
    return re.sub(r"\s+", " ", raw_title).strip(), link.split("#")[0]


def _published(entry) -> str | None:
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if parsed:
        return datetime.fromtimestamp(timegm(parsed), tz=timezone.utc).isoformat()
    for field in ("published", "updated", "author"):        # ACER: «Wed, 10/21/2026 - 08:50» (mês/dia/ano)
        m = RE_US_DATE.search(str(entry.get(field, "")))
        if m:
            mo, d, y, hh, mm = (int(x) for x in m.groups())
            try:
                return datetime(y, mo, d, hh, mm, tzinfo=timezone.utc).isoformat()
            except ValueError:
                return None
    return None


def parse_feed(text: str, source: Source, now: datetime) -> list[Item]:
    feed = feedparser.parse(text)
    items: list[Item] = []
    flt = re.compile(source.title_filter) if source.title_filter else None
    for e in feed.entries[:MAX_ITEMS_PER_FEED]:
        title, link = _title_and_link(e, source.url)
        if not title or not link or (flt and not flt.search(title)):
            continue
        published = _published(e)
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
