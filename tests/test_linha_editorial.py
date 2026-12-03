"""Linha editorial v3 (03/12/2026): relevância atribuída, continuidade por período, rótulo = documento.

Casos de aceitação definidos em claude/fluxo-energetico-passagem-a-implementacao.md.
"""
from datetime import date

from fluxo.config import load_config
from fluxo.models import Source
from fluxo.validate import validate
from fluxo.write.news import document_label, source_label
from tests.test_validate import BODY, _draft

TODAY = date(2026, 12, 3)


def _ed(project):
    return load_config(project).editorial


def _evidence(fixtures):
    return (fixtures / "erse_tarifas.txt").read_text()


# ---------------------------------------------------------------- «Porque importa» condicional e atribuída

def test_relevance_section_with_attribution_passes(project, fixtures):
    v = validate(_draft(), _evidence(fixtures), _ed(project), published=[], today=TODAY)
    assert v.ok, v.errors


def test_relevance_section_without_attribution_is_refused(project, fixtures):
    body = BODY.replace("Segundo a ERSE, a decisão", "A decisão")
    v = validate(_draft(body=body), _evidence(fixtures), _ed(project), published=[], today=TODAY)
    assert not v.ok
    assert any("relevância sem atribuição" in e for e in v.errors), v.errors


def test_news_without_relevance_section_passes(project, fixtures):
    """A terceira secção deixou de ser obrigatória: uma peça que termina no contexto é válida."""
    body = BODY.replace("## Porque importa\n\nSegundo a ERSE, a", "A") + (
        " O calendário tarifário mantém-se, pelo que a próxima revisão ordinária das tarifas reguladas só produz "
        "efeitos no início do ano gás seguinte, salvo decisão em contrário do regulador.")
    assert "Porque importa" not in body
    v = validate(_draft(body=body), _evidence(fixtures), _ed(project), published=[], today=TODAY)
    assert v.ok, v.errors


def test_missing_required_section_is_refused(project, fixtures):
    body = BODY.replace("## Contexto", "## Enquadramento")
    v = validate(_draft(body=body), _evidence(fixtures), _ed(project), published=[], today=TODAY)
    assert not v.ok
    assert any("Contexto" in e and "obrigatória" in e for e in v.errors), v.errors


# ---------------------------------------------------------------- continuidade: período, não título

SERIE = "Tarifas reguladas de gás natural sobem 6,4% desde outubro"


def test_same_indicator_new_period_is_not_repetition(project, fixtures):
    """Caso de aceitação 1: uma nova divulgação da mesma série passa."""
    publicado = [{"title": SERIE, "date": "2026-11-20", "period": "ano gás 2025-2026"}]
    d = _draft(period="ano gás 2026-2027")
    v = validate(d, _evidence(fixtures), _ed(project), published=publicado, today=TODAY)
    assert v.ok, v.errors


def test_same_indicator_same_period_is_repetition(project, fixtures):
    """Caso de aceitação 2: o mesmo facto, no mesmo período, continua recusado."""
    publicado = [{"title": SERIE, "date": "2026-11-20", "period": "ano gás 2026-2027"}]
    d = _draft(period="ano gás 2026-2027")
    v = validate(d, _evidence(fixtures), _ed(project), published=publicado, today=TODAY)
    assert not v.ok
    assert any("repetido" in e for e in v.errors), v.errors


def test_unknown_period_keeps_blocking_repetition(project, fixtures):
    """Artigos antigos não registam período: mantém-se a recusa anterior, por prudência."""
    publicado = [{"title": SERIE, "date": "2026-11-20"}]
    v = validate(_draft(period="ano gás 2026-2027"), _evidence(fixtures), _ed(project),
                 published=publicado, today=TODAY)
    assert not v.ok and any("repetido" in e for e in v.errors), v.errors


def test_repetition_outside_the_window_is_allowed(project, fixtures):
    publicado = [{"title": SERIE, "date": "2026-09-01", "period": "ano gás 2026-2027"}]
    v = validate(_draft(period="ano gás 2026-2027"), _evidence(fixtures), _ed(project),
                 published=publicado, today=TODAY)
    assert v.ok, v.errors


# ---------------------------------------------------------------- rótulo = documento consultado

def _source(url: str) -> Source:
    return Source(id="apren", name="notícias", institution="APREN", url=url, method="rss", geo="pt", lang="pt")


def test_label_names_the_document_when_the_feed_points_elsewhere():
    """Caso de aceitação 4: o feed da APREN reencaminha para imprensa; o rótulo não pode dizer APREN."""
    label, channel = document_label(_source("https://www.apren.pt/pt/noticias"),
                                    "https://sapo.pt/artigo/governo-extingue-centro")
    assert label == "sapo.pt"
    assert channel == "APREN — notícias"


def test_label_keeps_the_institution_for_its_own_document():
    src = _source("https://www.apren.pt/pt/noticias")
    label, channel = document_label(src, "https://apren.pt/pt/noticias/balanco-novembro")
    assert label == source_label(src)
    assert channel is None


def test_label_ignores_subdomains_and_www():
    src = Source(id="ren", name="comunicados", institution="REN", url="https://www.ren.pt/pt-pt/media",
                 method="rss", geo="pt", lang="pt")
    label, channel = document_label(src, "https://datahub.ren.pt/media/x.pdf")
    assert channel is None and label == source_label(src)
