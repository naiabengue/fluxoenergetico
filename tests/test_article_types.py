"""Tipo editorial: classificação e revisão obrigatória por classe (roteiro, §9.3 e §9.5)."""
import pytest

from fluxo.article_types import always_review, classify, structure
from fluxo.config import load_config
from fluxo.models import Draft


def _draft(title: str, lead: str = "", body: str = "") -> Draft:
    return Draft(kind="noticia", title=title, lead=lead, body=body, category="regulacao-politica")


# Títulos reais do arquivo de novembro e dezembro de 2026, os que a auditoria analisou.
CASOS = [
    ("Bruxelas dá dois meses a Portugal para transpor regras de eficiência energética", "regulacao"),
    ("ERSE atualiza tarifa de energia do mercado regulado do gás em Portugal continental", "servico"),
    ("Webinar debate flexibilidade do sistema elétrico e mercados", "evento"),
    ("Como a EIA padroniza a comparação entre diferentes fontes de energia", "explicador"),
    ("Renováveis asseguram 76,9% da eletricidade em Portugal Continental em novembro", "energia"),
    ("Brent a 83,33 dólares (15 dez.) e euro a 1,0704 dólares (18 dez.)", "mercado"),
    ("Governo retira autonomia ao Centro de Formação para a Transição Energética", "factual"),
]


def test_classifies_the_real_archive(project):
    ed = load_config(project).editorial
    for title, esperado in CASOS:
        assert classify(_draft(title), ed) == esperado, title


def test_service_wins_over_regulation_for_a_tariff():
    """Uma atualização de tarifas é regulatória e de serviço: o roteiro trata-a como serviço (§9.3 F)."""
    ed = {"article_types": {"order": ["servico", "regulacao"],
                            "servico": [r"\btarifa"], "regulacao": [r"\bdeliberação"]}}
    d = _draft("ERSE aprova tarifa por deliberação")
    assert classify(d, ed) == "servico"


def test_title_decides_before_the_body():
    ed = {"article_types": {"order": ["evento", "mercado"],
                            "evento": [r"\bwebinar"], "mercado": [r"\bbrent\b"]}}
    d = _draft("Webinar sobre mercados", body="O Brent subiu.")
    assert classify(d, ed) == "evento"


def test_security_incident_always_needs_review_even_as_factual(project):
    """A peça da ADENE não cai em nenhuma classe obrigatória, mas o padrão apanha-a (§9.5)."""
    ed = load_config(project).editorial
    d = _draft("ADENE sofre ataque informático e suspende o acesso ao SCE",
               lead="A agência confirmou um ataque informático aos seus sistemas.")
    d.article_type = classify(d, ed)
    assert d.article_type == "factual"
    assert "ataque inform" in always_review(ed, d)


def test_ordinary_piece_needs_no_mandatory_review(project):
    ed = load_config(project).editorial
    d = _draft("Produção mundial de eletricidade duplicou entre 2000 e 2025")
    d.article_type = classify(d, ed)
    assert always_review(ed, d) is None


# ------------------------------------------------- §9.3: a estrutura do corpo muda com o tipo da peça

def test_each_type_has_its_own_structure(project):
    ed = load_config(project).editorial
    assert '"## Quem é abrangido e desde quando"' in structure("regulacao", ed)
    assert '"## O que o consumidor pode fazer"' in structure("servico", ed)
    assert '"## A pergunta"' in structure("explicador", ed)
    assert "anunciado, a decorrer ou realizado" in structure("evento", ed)


def test_unknown_type_falls_back_to_the_general_structure(project):
    """Sem entrada para o tipo, mantém-se o comportamento anterior a 22/12/2026."""
    ed = load_config(project).editorial
    assert structure("inexistente", ed) == structure("factual", ed)


def test_prompt_carries_the_structure_of_the_predicted_type(project):
    """A estrutura tem de ir no prompt: é a diferença entre sete modelos e um molde único."""
    import json as _json

    from fluxo.models import Source
    from fluxo.write.news import draft_news
    from test_pipeline import _valid_llm_post

    enviados = []

    def espiao(url, **kw):
        enviados.append(_json.dumps(kw.get("json", {}), ensure_ascii=False))
        return _valid_llm_post(url, **kw)

    ed = load_config(project).editorial
    src = Source(id="erse-comunicados", name="Comunicados", institution="ERSE",
                 url="https://www.erse.pt/", method="rss")
    item = {"title": "ERSE atualiza tarifa de energia do mercado regulado do gás", "url": "https://www.erse.pt/x",
            "published": "2026-12-16"}
    draft = draft_news(item, src, "Texto da fonte sobre a tarifa. " * 20, ed, env={"GEMINI_API_KEY": "k"},
                       post=espiao)

    assert enviados, "nenhum pedido enviado ao modelo"
    prompt = enviados[0]
    assert "«servico»" in prompt
    assert "O que o consumidor pode fazer" in prompt
    assert "Quem é abrangido e desde quando" not in prompt     # a de regulacao não vai junto
    assert draft.ai["article_type_previsto"] == "servico"


def test_written_piece_decides_the_final_type(project):
    """O previsto molda o prompt; o que fica na peça sai do texto escrito.

    Aqui o item parece de serviço, mas a resposta do modelo é sobre tarifas — também servico. O que o
    teste fixa é que o valor final vem de classify(draft), não do palpite inicial.
    """
    from fluxo.models import Source
    from fluxo.write.news import draft_news
    from test_pipeline import _valid_llm_post

    ed = load_config(project).editorial
    src = Source(id="erse-comunicados", name="Comunicados", institution="ERSE",
                 url="https://www.erse.pt/", method="rss")
    item = {"title": "ERSE atualiza tarifa", "url": "https://www.erse.pt/x", "published": "2026-12-16"}
    draft = draft_news(item, src, "Texto. " * 20, ed, env={"GEMINI_API_KEY": "k"}, post=_valid_llm_post)
    assert draft.article_type == classify(draft, ed) == "servico"


def test_every_structure_has_matching_required_sections(project):
    """O prompt pedir umas secções e a validação exigir outras dá uma peça recusada por obedecer.

    Foi o defeito introduzido a 22/12 com os modelos por tipo e apanhado a 23/12, antes de chegar a uma peça
    real: `validation.required_sections` continuava a exigir «O que aconteceu» e «Contexto» a todas as peças.
    """
    at = load_config(project).editorial["article_types"]
    assert set(at["structures"]) == set(at["required_sections"])
    for tipo, seccoes in at["required_sections"].items():
        pedido = at["structures"][tipo]
        for s in seccoes:
            assert f'"## {s}' in pedido, f"{tipo}: «{s}» é exigida mas não é pedida no prompt"


def test_a_regulatory_piece_written_to_its_structure_passes_validation(project):
    """A prova do lado da validação: as secções novas chegam, as antigas não são exigidas."""
    from fluxo.validate import required_sections

    ed = load_config(project).editorial
    d = _draft("Bruxelas dá dois meses a Portugal para transpor regras de eficiência energética")
    d.article_type = classify(d, ed)
    assert d.article_type == "regulacao"
    exigidas = required_sections(d, ed)
    assert exigidas == ["O que foi decidido", "Quem é abrangido", "Próximos passos"]
    assert "O que aconteceu" not in exigidas


def test_unknown_type_keeps_the_general_required_sections(project):
    from fluxo.validate import required_sections

    ed = load_config(project).editorial
    d = _draft("Peça sem tipo conhecido")
    d.article_type = "inexistente"
    assert required_sections(d, ed) == ed["validation"]["required_sections"]


def test_required_sections_follow_the_type_that_shaped_the_prompt(project):
    """Título em inglês: previsto «factual», final «energia». A peça responde pelas secções que lhe pediram."""
    from fluxo.article_types import classify_text
    from fluxo.validate import required_sections

    ed = load_config(project).editorial
    previsto = classify_text("RENEWFM: 8 solar projects selected for €38.2 million in Finland and Bulgaria", "", ed)
    d = _draft("Mecanismo europeu financia oito projetos solares na Finlândia e Bulgária",
               body="O mecanismo apoia a produção de energia renovável.")
    d.article_type = classify(d, ed)
    d.ai = {"used": True, "article_type_previsto": previsto}
    assert (previsto, d.article_type) == ("factual", "energia")
    assert required_sections(d, ed) == ed["article_types"]["required_sections"]["factual"]


# Títulos reais recolhidos em dezembro de 2026.
TITULOS_EN = [
    ("Renewable energy statistics", "energia"),
    ("Electricity market indicators", "energia"),
    ("EU household gas prices decrease in first half of 2026", "energia"),
    ("ACER to consult on amendments to the electricity day-ahead capacity calculation methodology for Central Europe",
     "regulacao"),
    ("December infringements package: key decisions on energy", "regulacao"),
    ("Commission approves €2 billion Belgian State aid to support offshore wind energy", "regulacao"),
    ("ACER updates electricity rules for intraday capacity calculation in the Core region", "regulacao"),
    ("In focus: Industrial carbon management – how it works and why we need it", "explicador"),
    ("Commission publishes new study on cybersecurity of the gas, oil and hydrogen sectors", "factual"),
    ("IMF Executive Board Concludes 2026 Article IV Consultation with Cambodia", "factual"),
    ("Launch of consultation on the list of candidate PCIs and PMIs", "regulacao"),
    ("EIB backs subsidy-free Zeevonk Phase 1 offshore wind project in the Netherlands", "factual"),
]


@pytest.mark.parametrize("titulo,esperado", TITULOS_EN)
def test_english_titles_get_their_type(project, titulo, esperado):
    from fluxo.article_types import classify_text

    assert classify_text(titulo, "", load_config(project).editorial) == esperado


def test_english_terms_do_not_count_in_the_text(project):
    """As páginas do Eurostat citam regulamentos no corpo: isso não faz delas peças regulatórias."""
    from fluxo.article_types import classify_text

    ed = load_config(project).editorial
    texto = "Data are collected under Regulation (EC) No 1099/2008. How is consumption measured?"
    assert classify_text("Railway safety statistics in the EU", texto, ed) == "factual"
