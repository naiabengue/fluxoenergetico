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


# ---------------------------------------------------------------- portas de admissibilidade na seleção

from fluxo.gates import admissible, geo_focus          # noqa: E402
from fluxo.models import Item                          # noqa: E402

PT = Source(id="apren", name="notícias", institution="APREN", url="https://apren.pt", method="rss",
            geo="pt", lang="pt")
INTL = Source(id="iea", name="news", institution="AIE", url="https://iea.org", method="rss", lang="en")


def _item(title, summary="", source=PT):
    return Item(source_id=source.id, title=title, url="https://exemplo.pt/x", summary=summary, id="i1")


def test_webinar_without_material_consequence_is_out_of_scope(project):
    """Peça real do arquivo (20/11/2026): anúncio de evento não entra por mencionar energia."""
    v = admissible(_item("Webinar debate flexibilidade do sistema elétrico e mercados"), PT, _ed(project))
    assert not v.ok and v.determinant == "FORA-ÂMBITO", v


def test_event_with_material_consequence_is_admissible(project):
    v = admissible(_item("Webinar da ERSE apresenta a deliberação que aprova as tarifas de acesso às redes",
                         "A deliberação entra em vigor a 1 de janeiro."), PT, _ed(project))
    assert v.ok, v


def test_world_total_without_pt_eu_focus_is_out_of_scope(project):
    """Peça real do arquivo (28/11/2026): um total mundial não é notícia europeia."""
    v = admissible(_item("A produção mundial de eletricidade duplicou entre 2000 e 2025",
                         "A produção global de eletricidade mais do que duplicou no período.", INTL),
                   INTL, _ed(project))
    assert not v.ok and v.determinant == "FORA-ÂMBITO", v


def test_world_report_with_a_portuguese_result_is_admissible(project):
    v = admissible(_item("Relatório mundial da AIE aponta Portugal como quarto maior incorporador de renováveis",
                         "O relatório global dedica um capítulo a Portugal.", INTL), INTL, _ed(project))
    assert v.ok, v


def test_methodological_note_has_no_new_fact(project):
    """Peças reais do arquivo (18 e 25/11/2026): notas metodológicas, não notícias."""
    for titulo in ("Como a EIA padroniza a comparação entre diferentes fontes de energia",
                   "Como a EIA gere as discrepâncias nos dados de oferta e procura de energia"):
        v = admissible(_item(titulo, source=INTL), INTL, _ed(project))
        assert not v.ok and v.determinant == "SEM-NOVIDADE", (titulo, v)


def test_monthly_release_is_admissible(project):
    """Divulgação mensal da REN de 03/12/2026: é isto que a pauta deve acompanhar."""
    ren = Source(id="ren", name="comunicados", institution="REN", url="https://ren.pt", method="rss",
                 geo="pt", lang="pt")
    v = admissible(_item("Consumo de energia elétrica sobe e renováveis abastecem 66%",
                         "Informação mensal do sistema, novembro de 2026.", ren), ren, _ed(project))
    assert v.ok, v


def test_thin_source_text_is_refused_when_measured(project):
    v = admissible(_item("Balanço mensal de eletricidade renovável"), PT, _ed(project), text_chars=120)
    assert not v.ok and v.determinant == "SEM-EVIDÊNCIA", v


def test_geo_focus_needs_more_than_one_passing_mention(project):
    ed = _ed(project)
    uma = _item("Global hydrogen review 2026", "O relatório refere a Europa numa passagem.", INTL)
    assert not geo_focus(uma, INTL, ed)
    duas = _item("Global hydrogen review 2026",
                 "O relatório refere a Europa e dedica um capítulo a Portugal.", INTL)
    assert geo_focus(duas, INTL, ed)


def test_institution_of_the_territory_establishes_focus(project):
    assert geo_focus(_item("Balanço mensal"), PT, _ed(project))


# ---------------------------------------------------------------- visual a partir de valores verificados

from fluxo.visuals import attach, problems, render   # noqa: E402

EVID = ("A produção renovável abasteceu 66% do consumo, a produção não renovável 12% e o saldo importador os "
        "restantes 22%, informou a REN em novembro de 2026.")
SPEC = {"tipo": "composicao", "pergunta": "De que se compõe o abastecimento?", "unidade": "%",
        "universo": "sistema nacional", "periodo": "novembro de 2026", "fonte": "REN",
        "valores": [{"rotulo": "Renovável", "valor": 66}, {"rotulo": "Não renovável", "valor": 12},
                    {"rotulo": "Saldo importador", "valor": 22}]}


def test_visual_with_values_from_the_source_is_built(tmp_path):
    assert problems(SPEC, EVID) == []
    p = render(SPEC, tmp_path / "v.png")
    assert p.exists() and p.stat().st_size > 5000


def test_invented_value_discards_the_visual(tmp_path):
    """Caso de aceitação 7: nenhum valor que a fonte não sustenta entra num gráfico."""
    bad = {**SPEC, "valores": SPEC["valores"] + [{"rotulo": "Inventado", "valor": 99}]}
    why = problems(bad, EVID)
    assert why and "sem correspondência na fonte" in why[0], why


def test_visual_needs_a_source(tmp_path):
    assert problems({**SPEC, "fonte": ""}, EVID) == ["visual sem fonte identificada"]


def test_unknown_visual_type_is_refused():
    assert problems({**SPEC, "tipo": "nuvem de palavras"}, EVID)


def test_attach_drops_the_visual_without_failing_the_piece(tmp_path):
    """A falta de um gráfico não inviabiliza a peça; um gráfico inventado inviabilizaria."""
    d = _draft(slug="teste", visual={**SPEC, "valores": [{"rotulo": "X", "valor": 99}]})
    avisos = attach(d, EVID, tmp_path)
    assert d.visual is None and d.chart is None
    assert avisos and "visual descartado" in avisos[0]


def test_attach_builds_and_points_the_article_at_the_chart(tmp_path):
    d = _draft(slug="teste", visual=SPEC)
    assert attach(d, EVID, tmp_path) == []
    assert d.chart == "media/teste-visual.png"
    assert (tmp_path / "content" / d.chart).exists()


def test_regulatory_change_uses_a_table_not_a_chart(tmp_path):
    spec = {"tipo": "antes_depois", "fonte": "Diário da República, 1.ª série, n.º 206",
            "periodo": "24 de outubro de 2026", "cabecalho": ["", "Até 23/10", "Desde 24/10"],
            "linhas": [["Entidade formadora", "CTE", "CINEL"], ["Diploma em vigor", "163/2023", "466/2026/1"]]}
    assert problems(spec, "texto sem números") == []
    assert render(spec, tmp_path / "t.png").exists()


# ---------------------------------------------------------------- economia geral e discursos (04/12/2026)

from fluxo.themes import Theme                       # noqa: E402

A = Theme("economia", "ue", "A")
B = Theme("economia", "pt", "B")


def test_general_economy_does_not_fill_a_slot(project):
    """Decisão de 03/12: a camada A não preenche lugares; a ligação à energia tem de estar na evidência."""
    it = _item("Decisions taken by the Governing Council of the ECB", "Monetary policy decisions.", INTL)
    v = admissible(it, INTL, _ed(project), theme=A)
    assert not v.ok and v.determinant == "FORA-ÂMBITO", v
    assert "economia geral" in v.reason


def test_energy_linked_economy_still_enters(project):
    it = _item("Preços na produção industrial sobem impulsionados pela energia",
               "Índice de preços na produção industrial.", PT)
    assert admissible(it, PT, _ed(project), theme=B).ok


def test_theme_is_optional_for_the_gates(project):
    """Sem tema, a porta da camada A não se aplica (compatibilidade)."""
    assert admissible(_item("Balanço mensal de renováveis"), PT, _ed(project)).ok


def test_speeches_and_discussions_are_secondary(project):
    for titulo in ("Commissioner Jørgensen discusses solar energy and hydrogen",
                   "Discurso do presidente da ERSE sobre o mercado ibérico"):
        v = admissible(_item(titulo, source=PT), PT, _ed(project))
        assert not v.ok and v.determinant == "FORA-ÂMBITO", (titulo, v)


def test_a_decision_announced_in_a_speech_still_enters(project):
    v = admissible(_item("Comissária discute e aprova o regulamento que entra em vigor em janeiro",
                         "A Comissão aprovou o regulamento.", PT), PT, _ed(project))
    assert v.ok, v


# ---------------------------------------------------------------- agenda de acompanhamento (07/12/2026)

from fluxo import agenda                              # noqa: E402
from fluxo.store import Store                         # noqa: E402


def test_agenda_records_the_line_and_the_last_period(tmp_path):
    store = Store(tmp_path)
    d = _draft(slug="peca-1", period="outubro de 2026", data_status="observado")
    d.open_question = "falta o acumulado do ano"
    key = agenda.record(store, d, "2026-12-07T09:00:00+00:00")
    linha = agenda.lines(store)[key]
    assert linha["ultimo_periodo"] == "outubro de 2026"
    assert linha["questao_aberta"] == "falta o acumulado do ano"
    assert agenda.last_period(store, _draft(period="novembro de 2026")) == "outubro de 2026"


def test_agenda_keeps_the_history_of_periods(tmp_path):
    store = Store(tmp_path)
    agenda.record(store, _draft(slug="a", period="outubro de 2026"), "2026-11-20T09:00:00+00:00")
    key = agenda.record(store, _draft(slug="b", period="novembro de 2026"), "2026-12-07T09:00:00+00:00")
    assert agenda.lines(store)[key]["periodos"] == ["novembro de 2026", "outubro de 2026"]


def test_trigger_only_fires_on_its_date(tmp_path):
    store = Store(tmp_path)
    agenda.add_trigger(store, "erse-tarifas-2027", "2026-12-15", "Decisão das tarifas de 2027", "erse.pt", "reler")
    assert agenda.due(store, date(2026, 12, 7)) == []
    vencidos = agenda.due(store, date(2026, 12, 15))
    assert [g["id"] for g in vencidos] == ["erse-tarifas-2027"]
    assert agenda.close_trigger(store, "erse-tarifas-2027", "2026-12-15T12:00:00+00:00", "publicada")
    assert agenda.due(store, date(2026, 12, 20)) == []


def test_closing_an_unknown_trigger_reports_it(tmp_path):
    assert agenda.close_trigger(Store(tmp_path), "nao-existe", "2026-12-07T09:00:00+00:00") is False


# ---------------------------------------------------------------- verificações de significado

def test_declared_period_must_match_the_source(project, fixtures):
    v = validate(_draft(period="março de 2019"), _evidence(fixtures), _ed(project), published=[], today=TODAY)
    assert not v.ok and any("não corresponde à fonte" in e for e in v.errors), v.errors


def test_percentage_points_need_the_same_unit_in_the_source(project, fixtures):
    body = BODY.replace("## Contexto", "## Contexto\n\nA subida foi de 3,5 pontos percentuais no período.\n")
    v = validate(_draft(body=body), _evidence(fixtures), _ed(project), published=[], today=TODAY)
    assert not v.ok and any("pontos percentuais" in e for e in v.errors), v.errors


def test_forecast_status_must_be_written_as_one(project, fixtures):
    v = validate(_draft(data_status="previsão"), _evidence(fixtures), _ed(project), published=[], today=TODAY)
    assert not v.ok and any("sem marca no texto" in e for e in v.errors), v.errors


def test_universe_cannot_be_swapped(project, fixtures):
    """Produção e consumo não se trocam: se o texto diz «do consumo», a fonte tem de o dizer."""
    body = BODY.replace("## Contexto", "## Contexto\n\nA quota representou 40% do consumo nacional.\n")
    v = validate(_draft(body=body), _evidence(fixtures), _ed(project), published=[], today=TODAY)
    assert not v.ok and any("universo «do consumo»" in e for e in v.errors), v.errors


def test_old_act_requires_the_development_to_be_named(project, fixtures):
    """A antiguidade não demonstra ausência de novidade — mas exige dizer qual é o desenvolvimento."""
    v = validate(_draft(event_date="2026-10-23"), _evidence(fixtures), _ed(project), published=[], today=TODAY)
    assert not v.ok and any("desenvolvimento posterior" in e for e in v.errors), v.errors


def test_old_act_with_the_development_declared_passes(project, fixtures):
    d = _draft(event_date="2026-10-23", change="desenvolvimento posterior a um ato anterior")
    v = validate(d, _evidence(fixtures), _ed(project), published=[], today=TODAY)
    assert v.ok, v.errors


def test_recent_act_needs_no_development(project, fixtures):
    v = validate(_draft(event_date="2026-12-01"), _evidence(fixtures), _ed(project), published=[], today=TODAY)
    assert v.ok, v.errors


# ---------------------------------------------------------------- visual por resolver não vai aos dois canais

def test_discarded_visual_marks_the_piece_as_pending(tmp_path):
    d = _draft(slug="teste", visual={**SPEC, "valores": [{"rotulo": "X", "valor": 99}]})
    attach(d, EVID, tmp_path)
    assert d.visual_pending is True


def test_built_visual_leaves_nothing_pending(tmp_path):
    d = _draft(slug="teste", visual=SPEC)
    attach(d, EVID, tmp_path)
    assert d.visual_pending is False and d.chart


def test_due_trigger_appears_in_the_email(project):
    """Um assunto com data marcada entra no email quando a data chega — não depende de alguém se lembrar."""
    from fluxo.notify import suggestion_blocks, suggestion_text
    sug = {"date": "2026-12-15", "slots": [{"n": 1, "label": "Energia · Portugal", "empty": True,
                                            "codigo_motivo": "SEM-CANDIDATO", "motivo": "sem candidato"}],
           "agenda": [{"id": "erse-tarifas-2027", "dispara_em": "2026-12-15", "estado": "agenda com data",
                       "assunto": "ERSE: decisão das tarifas de 2027", "fonte": "erse.pt",
                       "nota": "reler todos os valores na decisão"}]}
    texto = "\n".join(suggestion_text(sug, {}))
    assert "Na agenda hoje (2026-12-15): ERSE: decisão das tarifas de 2027" in texto
    assert "reler todos os valores na decisão" in texto
    html = suggestion_blocks(sug, {})
    assert "Na agenda hoje" in html and "ERSE: decisão das tarifas de 2027" in html
