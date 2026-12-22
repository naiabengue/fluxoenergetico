"""Tipo editorial: classificação e revisão obrigatória por classe (roteiro, §9.3 e §9.5)."""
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
