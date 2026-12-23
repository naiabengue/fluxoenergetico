"""Mínimo do corpo (decisão do proprietário, 23/12/2026): pode baixar, mas a notícia tem de ser contextualizada."""
from datetime import date

from fluxo.config import load_config
from fluxo.models import Draft
from fluxo.validate import validate
from fluxo.write.news import PROMPT, body_rules

HOJE = date(2026, 12, 23)
FACTO = "O consumo de energia primária na União Europeia desceu face ao ano anterior, segundo os dados divulgados. "
CONTEXTO = "A comparação é feita com o ano anterior e abrange todos os Estados-Membros da União Europeia, com o mesmo método. "


def _erros(project, body, kind="noticia"):
    ed = load_config(project).editorial
    d = Draft(kind=kind, title="Consumo de energia na União Europeia desce", lead="Entrada.", body=body,
              category="dados-indicadores", key_points=["a", "b", "c"], tags=[],
              sources=[{"name": "Eurostat", "url": "https://ec.europa.eu/x"}], facts=[])
    return [e for e in validate(d, "Texto da fonte. " * 30, ed, [], today=HOJE).errors if e.startswith("corpo")]


def _corpo(factos, contexto):
    return "## O que aconteceu\n\n" + FACTO * factos + "\n\n## Contexto\n\n" + CONTEXTO * contexto


def test_short_body_with_context_is_accepted(project):
    body = _corpo(4, 2)
    assert 600 <= len(body) < 900
    assert _erros(project, body) == []


def test_short_body_without_real_context_is_refused(project):
    vazio = "## O que aconteceu\n\n" + FACTO * 6 + "\n\n## Contexto\n\nSem mais dados."
    sem = "## O que aconteceu\n\n" + FACTO * 6
    for body in (vazio, sem):
        assert 600 <= len(body) < 900
        assert len(_erros(project, body)) == 1 and "sem contexto" in _erros(project, body)[0]


def test_below_the_new_minimum_is_refused_even_with_context(project):
    body = _corpo(1, 2)
    assert len(body) < 600
    assert any("caracteres (limites 600" in e for e in _erros(project, body))


def test_long_body_and_data_pieces_do_not_need_the_extra_context(project):
    assert _erros(project, "## O que aconteceu\n\n" + FACTO * 10) == []
    assert _erros(project, "## Os números\n\n" + FACTO * 5, kind="dados") == []


def test_the_prompt_states_the_same_limits_as_the_validation(project):
    ed = load_config(project).editorial
    regra = body_rules(ed)
    for v in ("600", "900", str(ed["validation"]["news"]["min_context_chars"]), '"## Contexto"'):
        assert v in regra
    assert "{body_rules}" in PROMPT


def test_review_deadline_is_the_first_of_march(project):
    assert load_config(project).editorial["policy"]["review_email_until"] == "2027-03-01"
