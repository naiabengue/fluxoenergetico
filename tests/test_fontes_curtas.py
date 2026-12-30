"""Fontes que davam texto curto e lugares vazios (30/12/2026): PDF da ERSE, notícias do Eurostat e tipo «evento»."""
from types import SimpleNamespace

from fluxo.article_types import classify_text
from fluxo.config import load_config
from fluxo.sourcetext import canonical_url, pdf_links, source_text

ERSE = "https://www.erse.pt/comunicacao/comunicados/erse-aprova-tarifas/"
PAGINA = """<html><body><header><a href="/media/a/menu.pdf">Menu</a></header><main><h1>ERSE aprova tarifas</h1>
<a href="/media/b/perguntas.pdf">Perguntas</a> <a href="/media/c/comunicado_tse.pdf">Comunicado</a>
<a href="https://outro.pt/comunicado.pdf">Outro site</a></main>
<footer><a href="/media/d/feder.pdf">FEDER</a></footer></body></html>"""
LONGO = "<html><body><main>" + "Texto completo da notícia com dados. " * 40 + "</main></body></html>"


class Fetcher:
    def __init__(self, pages):
        self.pages, self.calls = pages, []

    def get(self, url):
        self.calls.append(url)
        html = self.pages.get(url)
        return html and SimpleNamespace(url=url, text=html, content=html.encode(), content_type="text/html")


def test_pdf_links_only_from_the_content_and_same_site():
    assert pdf_links(PAGINA, ERSE) == ["https://www.erse.pt/media/c/comunicado_tse.pdf",
                                       "https://www.erse.pt/media/b/perguntas.pdf"]


def test_short_page_follows_the_official_pdf(project, monkeypatch):
    src = load_config(project).source("erse-comunicados")
    monkeypatch.setattr("fluxo.extract.extract_pdf_text", lambda content: "Tarifas de 2027. " * 60)
    f = Fetcher({ERSE: PAGINA, "https://www.erse.pt/media/c/comunicado_tse.pdf": "%PDF"})
    assert source_text(f, src, ERSE).startswith("Tarifas de 2027.")
    assert f.calls == [ERSE, "https://www.erse.pt/media/c/comunicado_tse.pdf"]


def test_unreadable_pdf_does_not_stop_the_selection(project):
    src = load_config(project).source("erse-comunicados")
    f = Fetcher({ERSE: PAGINA, "https://www.erse.pt/media/c/comunicado_tse.pdf": "isto não é um PDF"})
    assert "ERSE aprova tarifas" in source_text(f, src, ERSE)


def test_eurostat_feed_address_leads_to_the_article(project):
    src = load_config(project).source("eurostat-news")
    curto = "https://ec.europa.eu/eurostat/product?code=ddn-20261223-3"
    final = "https://ec.europa.eu/eurostat/web/products-eurostat-news/w/ddn-20261223-3"
    assert canonical_url(curto) == final and canonical_url(final) is None
    f = Fetcher({curto: "<html><body>A redirecionar</body></html>", final: LONGO})
    assert len(source_text(f, src, curto)) >= 600


def test_conference_in_the_text_is_not_an_event(project):
    ed = load_config(project).editorial
    texto = "O presidente da EDP falou numa conferência. A tarifa regulada sobe."
    assert classify_text("Compra de eletricidade a Espanha dispara mais de 40%", texto, ed) == "energia"
    assert classify_text("Importações portuguesas de eletricidade a Espanha disparam", texto, ed) == "energia"
    assert classify_text("Conferência anual da APREN em março", "", ed) == "evento"
