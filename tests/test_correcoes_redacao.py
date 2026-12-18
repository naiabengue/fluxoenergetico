# Testes das 3 correções (ver claude/fluxo-energetico-falhas-redacao-2026-12-18.md)
import json as _json
from datetime import date

from fluxo.choose import draft_choice
from fluxo.config import load_config
from fluxo.validate import validate
from tests.test_pipeline import ERSE_PR
from tests.test_suggestions import NOW, Fetcher, _erse_sug
from tests.test_validate import BODY, _draft

TODAY = date(2026, 12, 18)


def _ed(project):
    return load_config(project).editorial


def _sequence(*defeitos):
    """post falso: devolve, por ordem, rascunhos com o defeito indicado ('periodo', 'curto', 'periodo+curto' ou '')."""
    from tests.test_pipeline import _valid_llm_post

    calls = []
    good = _valid_llm_post("x").json()["candidates"][0]["content"]["parts"][0]["text"]

    def post(url, headers=None, json=None, timeout=None):
        i = min(len(calls), len(defeitos) - 1)
        calls.append(json)
        data = _json.loads(good)
        if "periodo" in defeitos[i]:
            data["period"] = "março de 2019"                       # não existe na fonte
        if "curto" in defeitos[i]:
            data["body_markdown"] = "## O que aconteceu\n\nSubida de 6,4%.\n\n## Contexto\n\nMercado regulado."

        class R:
            status_code = 200

            def json(self):
                return {"candidates": [{"content": {"parts": [{"text": _json.dumps(data, ensure_ascii=False)}]}}]}
        return R()
    return post, calls


def test_meaning_refusal_is_rewritten(project, tmp_path):
    """07/12/2026: as verificações de significado novas não entraram na lista e davam zero reescritas."""
    cfg, store, sug, _ = _erse_sug(project)
    from conftest import FIXTURES
    f = Fetcher({ERSE_PR: (FIXTURES / "erse_tarifas.html").read_text()})
    post, calls = _sequence("periodo", "")
    out = draft_choice(cfg, store, f, NOW, {"GEMINI_API_KEY": "k"}, sug, 1, tmp_path / "d", post=post)
    assert out["result"] == "rever" and out["revisions"] == 1 and len(calls) == 2


def test_one_meaning_error_does_not_block_rewriting_the_others(project, tmp_path):
    """17/12/2026: «corpo com 786 caracteres» era corrigível, mas vinha com dois erros de significado e não teve
    uma única tentativa — o `all(...)` exigia que TODOS os erros fossem corrigíveis."""
    cfg, store, sug, _ = _erse_sug(project)
    from conftest import FIXTURES
    f = Fetcher({ERSE_PR: (FIXTURES / "erse_tarifas.html").read_text()})
    post, calls = _sequence("periodo+curto", "")
    out = draft_choice(cfg, store, f, NOW, {"GEMINI_API_KEY": "k"}, sug, 1, tmp_path / "d", post=post)
    assert out["result"] == "rever" and out["revisions"] == 1 and len(calls) == 2


def test_duplicate_article_is_still_never_rewritten(project, tmp_path):
    """O contrário também tem de valer: um artigo repetido não se corrige reescrevendo."""
    from fluxo.publish import write_article
    from test_site import _news

    cfg, store, sug, _ = _erse_sug(project)
    write_article(_news(title="Tarifas reguladas de gás natural sobem 6,4% desde outubro", review="pr"), project,
                  NOW.replace(day=1))
    from conftest import FIXTURES
    f = Fetcher({ERSE_PR: (FIXTURES / "erse_tarifas.html").read_text()})
    post, calls = _sequence("")
    out = draft_choice(cfg, store, f, NOW, {"GEMINI_API_KEY": "k"}, sug, 1, tmp_path / "d", post=post)
    assert out["result"] == "recusada" and out["revisions"] == 0 and len(calls) == 1


# ── Fonte em inglês: as verificações de palavras comparavam português com o texto original ────────────────────

EN_EVIDENCE = (
    "Energy efficiency statistics. In November 2026 the European Commission published updated figures on final "
    "energy consumption in the European Union. Final energy consumption reached 6,4% below the 2030 efficiency "
    "target, while primary energy consumption fell by 1,30% over the same period. The data cover about 30 mil "
    "reporting units across the regulated market and the liberalised market. Eurostat notes that final energy "
    "consumption in transport remains the largest component, at 1 600 petajoules, and that mainland Portugal "
    "reports separately from the autonomous regions. The figures refer to November 2026 and are published as "
    "definitive, with no revision foreseen for the current year."
)


def _en_draft():
    d = _draft(period="novembro de 2026")
    d.body = BODY.replace("## Contexto", "## Contexto\n\nA evolução do consumo final é a referida pela fonte.\n")
    d.facts = [{"claim": "6,4% abaixo da meta",
                "evidence": "Final energy consumption reached 6,4% below the 2030 efficiency target"},
               {"claim": "30 mil unidades",
                "evidence": "The data cover about 30 mil reporting units across the regulated market"}]
    return d


def test_portuguese_period_matches_an_english_source(project):
    """09/12/2026 (BCE): «período «novembro de 2026» não corresponde à fonte (sem novembro)» — a fonte diz November."""
    v = validate(_en_draft(), EN_EVIDENCE, _ed(project), published=[], today=TODAY)
    assert not any("não corresponde à fonte" in e for e in v.errors), v.errors


def test_portuguese_universe_matches_an_english_source(project):
    """17 e 18/12/2026 (Eurostat): «universo «do consumo» não aparece na fonte» — a fonte diz consumption."""
    v = validate(_en_draft(), EN_EVIDENCE, _ed(project), published=[], today=TODAY)
    assert not any("universo «do consumo»" in e for e in v.errors), v.errors


def test_a_swapped_universe_is_still_caught(project):
    """A regra tem de continuar a apanhar a troca: o texto diz produção, a fonte só fala de consumo."""
    d = _en_draft()
    d.body = BODY.replace("## Contexto", "## Contexto\n\nO valor é da produção, segundo a fonte.\n")
    v = validate(d, EN_EVIDENCE, _ed(project), published=[], today=TODAY)
    assert any("universo «da produção»" in e for e in v.errors), v.errors


# ── event_date: o ato divulgado, não o período medido ─────────────────────────────────────────────────────────

def test_prompt_separates_the_act_date_from_the_measured_period(project, fixtures):
    """14/12/2026 (INE): a IA pôs 2026-10-01 (o mês medido) e a validação leu 74 dias de atraso."""
    from fluxo.write.news import PROMPT

    assert "NÃO é o período a que os dados se referem" in PROMPT
    assert "event_date" in PROMPT and "destaque" in PROMPT


def test_statistical_release_passes_when_the_act_date_is_the_release(project, fixtures):
    d = _draft(event_date="2026-12-17", change="novo período")
    v = validate(d, (fixtures / "erse_tarifas.txt").read_text(), _ed(project), published=[], today=TODAY)
    assert not any("o acontecimento é de" in e for e in v.errors), v.errors
