"""Texto da fonte para redigir e validar: a página do artigo ou, se não abrir (ou vier curta), o documento oficial
para que ela remete (PDF do mesmo site), a página definitiva do Eurostat ou o texto completo que o feed oficial da
mesma fonte publica. Só canais oficiais; o robô identifica-se e respeita o robots.txt."""
from __future__ import annotations

import re
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from .collect.rss import feed_entry_text
from .extract import extract_text
from .models import Source

MIN_SOURCE_CHARS = 600
MAX_PDFS = 2
RE_EUROSTAT = re.compile(r"^https://ec\.europa\.eu/eurostat/(?:[a-z]{2}/)?product\?code=(ddn-\d{8}-\d+)$", re.I)


def canonical_url(url: str) -> str | None:
    """Página definitiva de uma notícia do Eurostat. O feed dá um endereço de reencaminhamento sem o texto."""
    m = RE_EUROSTAT.match(url)
    return f"https://ec.europa.eu/eurostat/web/products-eurostat-news/w/{m.group(1).lower()}" if m else None


def pdf_links(html: str, page_url: str) -> list[str]:
    """PDF do mesmo site ligados no conteúdo da página (sem menus nem rodapé), com os comunicados à frente.
    As páginas de comunicados da ERSE só têm o título e as ligações para os documentos."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["nav", "header", "footer", "aside"]):
        tag.decompose()
    host, out = urlsplit(page_url).netloc, []
    for a in soup.find_all("a", href=True):
        link = urljoin(page_url, a["href"])
        parts = urlsplit(link)
        if parts.netloc == host and parts.path.lower().endswith(".pdf") and link not in out:
            out.append(link)
    return sorted(out, key=lambda u: "comunicado" not in u.lower())[:MAX_PDFS]


def source_text(fetcher, source: Source, url: str, min_chars: int = MIN_SOURCE_CHARS) -> str:
    resp = fetcher.get(url)
    text = extract_text(resp) if resp else ""
    if len(text) >= min_chars:
        return text
    alternatives = [canonical_url(url)]
    if resp and "pdf" not in resp.content_type and not urlsplit(resp.url).path.lower().endswith(".pdf"):
        alternatives += pdf_links(resp.text, resp.url)
    for link in filter(None, alternatives):
        r = fetcher.get(link)
        try:
            alt = extract_text(r) if r else ""
        except Exception:                 # PDF ilegível: segue para a alternativa seguinte
            alt = ""
        if len(alt) > len(text):
            text = alt
        if len(text) >= min_chars:
            return text
    if source.method != "rss":
        return text
    for feed in source.feeds or []:
        r = fetcher.get(feed)
        if r is None:
            continue
        alt = feed_entry_text(r.text, url)
        if len(alt) > len(text):
            text = alt
    return text
