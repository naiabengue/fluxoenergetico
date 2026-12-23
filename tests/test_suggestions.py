"""Manchetes diárias (desenho de 30/11, revisto a 03/12/2026): só Portugal e UE, escolha pelo email."""
import json
from datetime import date, datetime, timedelta, timezone

import pytest

from fluxo import choose, suggest
from fluxo.choose import Refused, check_choice, draft_choice, pick_reserve, record_choice
from fluxo.collect.rss import feed_entry_text
from fluxo.config import load_config
from fluxo.http import Response
from fluxo.models import Item
from fluxo.review import token_hash
from fluxo.scoring import score
from fluxo.sourcetext import source_text
from fluxo.store import Store
from fluxo.themes import Theme, classify
from test_pipeline import ERSE_PR, _valid_llm_post

NOW = datetime(2026, 12, 4, 8, 30, tzinfo=timezone.utc)          # sexta-feira
LONG = "<html><body><article>" + ("Texto longo da fonte com números e contexto. " * 40) + "</article></body></html>"
SHORT = "<html><body><article>Curto.</article></body></html>"


class Fetcher:
    def __init__(self, pages=None):
        self.pages = pages or {}
        self.errors = {}
        self.calls = []

    def get(self, url, headers=None, check_robots=True):
        self.calls.append(url)
        if url not in self.pages:
            return None
        text = self.pages[url]
        return Response(url=url, status=200, text=text, content=text.encode(), headers={"content-type": "text/html"})


def _item(src, title, url, summary="", now=NOW):
    when = now.replace(hour=0).isoformat()
    return Item(source_id=src, title=title, url=url, published=when, collected_at=when, summary=summary)


def _store(project, items):
    store = Store(project)
    store.add_items(items)
    return store


ITEMS = [
    _item("erse-comunicados", "ERSE aprova tarifas de eletricidade para 2027", "https://erse.pt/a",
          "Tarifas de eletricidade em Portugal."),
    _item("apren", "Produção renovável em Portugal bate recorde em novembro", "https://apren.pt/b",
          "Energia eólica e solar."),
    _item("adene", "Eficiência energética: novo programa para edifícios", "https://adene.pt/c",
          "Programa nacional de eficiência energética em Portugal."),
    _item("eurostat-news", "54% of EU electricity came from renewables in Q2 2026", "https://ec.europa.eu/d",
          "Renewable electricity in the EU."),
    _item("eurostat-news", "Natural gas prices for households in the EU fell", "https://ec.europa.eu/e",
          "Gas prices in the EU."),
    _item("eurostat-news", "Euro area annual inflation down to 2.1%", "https://ec.europa.eu/f",
          "Euro area inflation, consumer prices."),
    _item("ine-destaques", "Taxa de variação homóloga do IPC diminuiu para 3,4%", "https://ine.pt/g",
          "Índice de preços no consumidor, inflação."),
    _item("eia", "Nevada relies on neighboring states for its transport fuels", "https://eia.gov/h",
          "Petroleum products and fuel in Nevada."),
]
PAGES = {it.url: LONG for it in ITEMS}


# ── Temas e geografia ────────────────────────────────────────────────────────────────────────────────────────

def test_classify_slots_pt_eu_only(project):
    cfg = load_config(project)
    th = {it.url: classify(it, cfg.source(it.source_id), cfg.editorial) for it in ITEMS}
    assert th["https://erse.pt/a"] == Theme("energia", "pt")
    assert th["https://ec.europa.eu/d"] == Theme("energia", "ue")
    assert th["https://ec.europa.eu/f"] == Theme("economia", "ue", "B")
    assert th["https://ine.pt/g"] == Theme("economia", "pt", "B")
    assert th["https://eia.gov/h"] is None                                # EUA: nunca é manchete


def test_classify_excludes_general_off_topic_excluded_and_dataset_notices(project):
    cfg = load_config(project)
    ed = cfg.editorial
    a = _item("ine-destaques", "A taxa de desemprego situou-se em 5,7%", "https://ine.pt/x")
    assert classify(a, cfg.source("ine-destaques"), ed) == Theme("economia", "pt", "A")
    waste = _item("eurostat-news", "2.3 million tonnes of textile waste generated in 2024", "https://ec.europa.eu/w")
    assert classify(waste, cfg.source("eurostat-news"), ed) is None
    excluido = _item("adene", "ENTEX publica relatório sobre combustíveis em Portugal", "https://adene.pt/e")
    assert classify(excluido, cfg.source("adene"), ed) is None
    notice = _item("eurostat-data-updates", 'NRG_STK_OAM - "Dataset: updated data"', "https://ec.europa.eu/n",
                   "Oil stocks in the EU")
    assert classify(notice, cfg.source("eurostat-data-updates"), ed) is None


def test_economy_score_has_no_energy_block(project):
    cfg = load_config(project)
    it = _item("ine-destaques", "A taxa de desemprego situou-se em 5,7%", "https://ine.pt/x")
    src = cfg.source("ine-destaques")
    th = classify(it, src, cfg.editorial)
    sc = score(it, src, cfg.editorial, NOW, theme=th)
    assert "sem relação com energia" not in sc.blocked and sc.parts["energia"] == 10
    b = score(ITEMS[6], src, cfg.editorial, NOW, theme=Theme("economia", "pt", "B"))
    assert b.parts["energia"] == 30


# ── Texto da fonte ───────────────────────────────────────────────────────────────────────────────────────────

FEED = """<?xml version="1.0"?><rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel>
<item><title>Artigo</title><link>https://apren.pt/b</link><description>Resumo curto.</description>
<content:encoded><![CDATA[<p>""" + ("Parágrafo completo do artigo com dados. " * 40) + """</p>]]></content:encoded></item>
</channel></rss>"""


def test_feed_entry_text_returns_full_content():
    assert len(feed_entry_text(FEED, "https://apren.pt/b/")) > 1000
    assert feed_entry_text(FEED, "https://apren.pt/outro") == ""


def test_source_text_falls_back_to_the_official_feed(project):
    src = load_config(project).source("apren")
    f = Fetcher({src.feeds[0]: FEED})                               # a página do artigo não abre
    assert len(source_text(f, src, "https://apren.pt/b", 600)) >= 600
    page = Fetcher({"https://apren.pt/b": LONG, src.feeds[0]: FEED})
    source_text(page, src, "https://apren.pt/b", 600)
    assert page.calls == ["https://apren.pt/b"]                     # página boa: não vai ao feed


# ── Seleção ──────────────────────────────────────────────────────────────────────────────────────────────────

def test_six_slots_pt_eu_two_per_energy_theme(project):
    cfg = load_config(project)
    sug = suggest.build_suggestions(cfg, _store(project, ITEMS), Fetcher(PAGES), NOW)
    themes = [s["theme"] for s in sug["slots"]]
    assert themes == ["energia-pt", "energia-pt", "energia-ue", "energia-ue", "economia-pt", "economia-ue"]
    shown = [s for s in sug["slots"] if not s["empty"]]
    assert len({s["item_id"] for s in shown}) == len(shown) == 6     # os dois lugares de cada tema: itens diferentes
    assert not any("eia.gov" in s["url"] for s in shown)
    assert all(s["text_chars"] >= 600 for s in shown)


def test_short_source_text_is_skipped_and_empty_slot_marked(project):
    cfg = load_config(project)
    pages = dict(PAGES, **{"https://erse.pt/a": SHORT})
    items = [ITEMS[0], ITEMS[1], ITEMS[3]]
    sug = suggest.build_suggestions(cfg, _store(project, items), Fetcher(pages), NOW)
    pt = [s for s in sug["slots"] if s["theme"] == "energia-pt"]
    assert pt[0]["url"] == "https://apren.pt/b" and pt[1]["empty"]
    assert [s["empty"] for s in sug["slots"] if s["theme"].startswith("economia")] == [True, True]


def test_processed_items_and_old_items_are_not_suggested(project):
    cfg = load_config(project)
    store = _store(project, ITEMS)
    store.mark_processed(ITEMS[0].id, "rever", NOW.isoformat())
    old = _item("erse-comunicados", "ERSE: consulta pública sobre redes de gás", "https://erse.pt/old")
    old.collected_at = old.published = "2026-11-20T00:00:00+00:00"
    store.add_items([old])
    sug = suggest.build_suggestions(cfg, store, Fetcher(dict(PAGES, **{old.url: LONG})), NOW)
    urls = {s.get("url") for s in sug["slots"]}
    assert "https://erse.pt/a" not in urls and old.url not in urls


def test_yesterdays_unchosen_suggestion_goes_to_the_back(project):
    cfg = load_config(project)
    store = _store(project, ITEMS)
    first = suggest.build_suggestions(cfg, store, Fetcher(PAGES), NOW)
    top = first["slots"][0]["item_id"]
    again = suggest.build_suggestions(cfg, store, Fetcher(PAGES), NOW, previous=first)
    assert again["slots"][0]["item_id"] != top and again["slots"][1]["item_id"] == top


def test_same_event_appears_once(project):
    cfg = load_config(project)
    twin = _item("apren", "ERSE aprova tarifas de eletricidade para 2027 em Portugal", "https://apren.pt/twin",
                 "Tarifas de eletricidade.")
    store = _store(project, [ITEMS[0], twin])
    sug = suggest.build_suggestions(cfg, store, Fetcher(dict(PAGES, **{twin.url: LONG})), NOW)
    assert len([s for s in sug["slots"] if not s["empty"]]) == 1


def test_translate_failure_keeps_original_titles(project):
    cfg = load_config(project)
    sug = suggest.build_suggestions(cfg, _store(project, ITEMS), Fetcher(PAGES), NOW)
    out = suggest.translate(sug, cfg.editorial, env={})
    ue = next(s for s in out["slots"] if s["theme"] == "energia-ue")
    assert ue["title_pt"] == ue["title"]


def test_translate_uses_one_call_and_skips_portuguese(project):
    cfg = load_config(project)
    sug = suggest.build_suggestions(cfg, _store(project, ITEMS), Fetcher(PAGES), NOW)
    sent = []

    def post(url, headers=None, json=None, timeout=None):
        sent.append(json)
        items = [{"n": s["n"], "titulo": f"PT {s['n']}", "resumo": "resumo"} for s in sug["slots"]
                 if not s["empty"] and s.get("lang") != "pt"]

        class R:
            status_code = 200

            def json(self):
                return {"candidates": [{"content": {"parts": [{"text": __import__("json").dumps({"itens": items})}]}}]}
        return R()
    out = suggest.translate(sug, cfg.editorial, env={"GEMINI_API_KEY": "k"}, post=post)
    assert len(sent) == 1
    ue = next(s for s in out["slots"] if s["theme"] == "energia-ue")
    pt = next(s for s in out["slots"] if s["theme"] == "energia-pt")
    assert ue["title_pt"] == f"PT {ue['n']}" and pt["title_pt"] == pt["title"]


def test_issue_choice_links_stores_only_hashes(project):
    cfg = load_config(project)
    sug = suggest.build_suggestions(cfg, _store(project, ITEMS), Fetcher(PAGES), NOW)
    links = suggest.issue_choice_links(sug, "https://x/escolher/")
    assert set(links) == {s["n"] for s in suggest.available(sug)}
    token = links[1].split("t=")[1]
    assert token not in json.dumps(sug) and token_hash(token) in sug["hashes"]["1"]
    assert links[1].startswith("https://x/escolher/?d=2026-12-04&n=1&t=")


# ── Escolha ──────────────────────────────────────────────────────────────────────────────────────────────────

def _sug(project, pages=PAGES, items=ITEMS, now=NOW):
    cfg = load_config(project)
    store = _store(project, items)
    sug = suggest.build_suggestions(cfg, store, Fetcher(pages), now)
    links = suggest.issue_choice_links(sug, "https://x/escolher/")
    suggest.save(project, sug)
    return cfg, store, sug, {n: u.split("t=")[1] for n, u in links.items()}


def test_check_choice_accepts_valid_code_and_refuses_the_rest(project):
    _, _, sug, tokens = _sug(project)
    day = date(2026, 12, 4)
    assert check_choice(sug, 1, tokens[1], day, 3)["n"] == 1
    with pytest.raises(Refused, match="não corresponde"):
        check_choice(sug, 2, tokens[1], day, 3)                     # código de outra manchete
    with pytest.raises(Refused, match="expirada"):
        check_choice(sug, 1, tokens[1], date(2026, 12, 8), 3)
    with pytest.raises(Refused, match="formato"):
        check_choice(sug, 1, "x", day, 3)
    sug["slots"][5]["empty"] = True
    with pytest.raises(Refused, match="não teve manchete"):
        check_choice(sug, 6, None, day, 3)


def test_check_choice_refuses_already_chosen(project):
    _, _, sug, tokens = _sug(project)
    record_choice(project, "2026-12-04", 1, "rever", NOW.isoformat(), pr=30, title="t", item_id=sug["slots"][0]["item_id"])
    with pytest.raises(Refused, match="já escolhida às 08:30"):
        check_choice(suggest.load(project, "2026-12-04"), 1, tokens[1], date(2026, 12, 4), 3)


def _erse_sug(project, now=NOW):
    erse = _item("erse-comunicados", "Tarifas de gás natural aumentam 6,4% no mercado regulado", ERSE_PR,
                 "Tarifas de gás natural em Portugal.", now=now)
    from conftest import FIXTURES
    pages = {ERSE_PR: (FIXTURES / "erse_tarifas.html").read_text()}
    return _sug(project, pages, [erse], now=now)


def test_draft_choice_until_deadline_goes_to_review_without_images(project, tmp_path):
    cfg, store, sug, _ = _erse_sug(project)
    from conftest import FIXTURES
    f = Fetcher({ERSE_PR: (FIXTURES / "erse_tarifas.html").read_text()})
    out = draft_choice(cfg, store, f, NOW, {"GEMINI_API_KEY": "k", "CF_ACCOUNT_ID": "a", "CF_API_TOKEN": "b"},
                       sug, 1, tmp_path / "drafts", post=_valid_llm_post)
    assert out["result"] == "rever" and out["slug"]
    text = (tmp_path / "drafts" / out["path"]).read_text()
    assert "review: pr" in text and "image:" not in text.split("---")[1].replace("image: null", "")
    assert not list((tmp_path / "drafts").rglob("*.jpg"))           # imagens só depois de aprovar


def test_draft_choice_after_deadline_publishes(project, tmp_path):
    """Depois do prazo, uma peça que não é de classe obrigatória publica-se sozinha.

    A peça desta fixture é de tarifas, logo `servico`: sem limpar always_review_types iria sempre a
    revisão, e é isso que o teste seguinte verifica. Aqui interessa só o efeito da data.
    """
    after = NOW.replace(day=28)
    cfg, store, sug, _ = _erse_sug(project, now=after)
    cfg.editorial["policy"]["review_email_until"] = "2026-12-27"   # prazo terminado nesta data
    cfg.editorial["policy"]["always_review_types"] = []
    from conftest import FIXTURES
    f = Fetcher({ERSE_PR: (FIXTURES / "erse_tarifas.html").read_text()})
    out = draft_choice(cfg, store, f, after, {"GEMINI_API_KEY": "k"}, sug, 1, tmp_path / "d", post=_valid_llm_post)
    assert out["result"] == "publicar", out["errors"]
    assert "review: auto" in (tmp_path / "d" / out["path"]).read_text()


def test_service_piece_still_goes_to_review_after_the_deadline(project, tmp_path):
    """§9.5 do roteiro: a classe da peça manda sobre a data e sobre auto_publish_news.

    É a regra que permite retirar review_email_until sem deixar tarifas, decisões públicas e incidentes
    de segurança a publicar sem ninguém ler.
    """
    after = NOW.replace(day=28)
    cfg, store, sug, _ = _erse_sug(project, now=after)
    cfg.editorial["policy"]["auto_publish_news"] = True            # prazo terminado e publicação automática ligada
    from conftest import FIXTURES
    f = Fetcher({ERSE_PR: (FIXTURES / "erse_tarifas.html").read_text()})
    out = draft_choice(cfg, store, f, after, {"GEMINI_API_KEY": "k"}, sug, 1, tmp_path / "d", post=_valid_llm_post)
    assert out["result"] == "rever", out
    assert out["article_type"] == "servico"
    assert "tipo «servico»" in out["revisao_obrigatoria"]


def test_draft_choice_refuses_unreadable_source_and_invented_numbers(project, tmp_path):
    cfg, store, sug, _ = _erse_sug(project)
    out = draft_choice(cfg, store, Fetcher({}), NOW, {"GEMINI_API_KEY": "k"}, sug, 1, tmp_path / "d",
                       post=_valid_llm_post)
    assert out["result"] == "recusada" and out["errors"] == ["texto da fonte indisponível"]
    from conftest import FIXTURES
    html = (FIXTURES / "erse_tarifas.html").read_text().replace("6,4%", "5,1%")
    out = draft_choice(cfg, store, Fetcher({ERSE_PR: html}), NOW, {"GEMINI_API_KEY": "k"}, sug, 1, tmp_path / "e",
                       post=_valid_llm_post)
    assert out["result"] == "recusada" and out["errors"]


def test_draft_choice_without_ai_fails_and_can_be_chosen_again(project, tmp_path):
    cfg, store, sug, tokens = _erse_sug(project)
    from conftest import FIXTURES
    f = Fetcher({ERSE_PR: (FIXTURES / "erse_tarifas.html").read_text()})
    out = draft_choice(cfg, store, f, NOW, {}, sug, 1, tmp_path / "d")
    assert out["result"] == "falhou"
    record_choice(project, "2026-12-04", 1, "falhou", NOW.isoformat(), hashes={"2": ["abc"]})
    again = suggest.load(project, "2026-12-04")
    assert check_choice(again, 1, tokens[1], date(2026, 12, 4), 3) and "abc" in again["hashes"]["2"]


def test_record_choice_reapplies_and_keeps_both(project):
    _, store, sug, _ = _sug(project)
    a, b = sug["slots"][0]["item_id"], sug["slots"][4]["item_id"]
    record_choice(project, "2026-12-04", 1, "rever", NOW.isoformat(), pr=31, title="A", item_id=a,
                  hashes={"2": ["h1"]})
    record_choice(project, "2026-12-04", 5, "publicar", NOW.isoformat(), title="B", item_id=b,
                  hashes={"2": ["h1", "h2"]})
    final = suggest.load(project, "2026-12-04")
    assert set(final["chosen"]) == {"1", "5"} and final["hashes"]["2"][-2:] == ["h1", "h2"]
    assert final["hashes"]["2"].count("h1") == 1
    processed = Store(project).processed()
    assert processed[a]["decision"] == "rever" and processed[b]["decision"] == "publicar"


def test_pick_reserve_prefers_energy_and_skips_when_chosen_or_weekend(project):
    _, _, sug, _ = _sug(project)
    n = pick_reserve(sug, date(2026, 12, 4))
    assert sug["slots"][n - 1]["theme"].startswith("energia")
    assert pick_reserve(sug, date(2026, 12, 5)) is None                    # sábado
    assert pick_reserve(sug, date(2026, 12, 8)) is None                    # 8 de dezembro: feriado
    sug["chosen"] = {"3": {"status": "rever"}}
    assert pick_reserve(sug, date(2026, 12, 4)) is None


def test_needs_review_until_the_configured_deadline(project):
    ed = load_config(project).editorial
    ate = date.fromisoformat(ed["policy"]["review_email_until"])
    assert choose.needs_review(ed, ate) and not choose.needs_review(ed, ate + timedelta(days=1))


def test_new_eu_sources_fill_the_eu_slots(project):
    """03/12: Comissão Europeia (Energia), ACER e BCE por RSS oficial; contam como UE pela própria fonte."""
    cfg = load_config(project)
    ed = cfg.editorial
    ce = _item("ce-energia", "Commission launches call for cross-border energy infrastructure projects",
               "https://energy.ec.europa.eu/news/x", "Electricity grids and hydrogen networks.")
    assert classify(ce, cfg.source("ce-energia"), ed) == Theme("energia", "ue")
    acer = _item("acer", "Hydrogen and electricity growing in the market, not fast enough", "https://acer.europa.eu/n")
    assert classify(acer, cfg.source("acer"), ed) == Theme("energia", "ue")
    ecb = _item("ecb-press", "Monetary policy decisions: key interest rates unchanged", "https://ecb.europa.eu/p")
    assert classify(ecb, cfg.source("ecb-press"), ed) == Theme("economia", "ue", "B")


def test_email_summary_is_cut_at_a_word():
    assert suggest.short("a " * 10) == ("a " * 10).strip()
    cut = suggest.short("palavra " * 60, 50)
    assert cut.endswith("…") and len(cut) <= 51 and cut[:-1].split()[-1] == "palavra"


# ── Reescrever quando a verificação recusa (03/12/2026: 2 escolhas recusadas por frases copiadas) ─────────────

COPIED = ("A ERSE refere que a evolução resulta sobretudo do aumento dos custos de aquisição de gás natural "
          "nos mercados grossistas.")


def _llm_sequence(*bodies_with_copy):
    """post falso: devolve, por ordem, rascunhos com (True) ou sem (False) a frase copiada da fonte."""
    import json as _json

    calls = []
    good = _valid_llm_post("x").json()["candidates"][0]["content"]["parts"][0]["text"]

    def post(url, headers=None, json=None, timeout=None):
        i = min(len(calls), len(bodies_with_copy) - 1)
        calls.append(json)
        data = _json.loads(good)
        if bodies_with_copy[i]:
            # A frase substituída tem de existir no corpo da fixtura: mudou com a estrutura de «servico».
            data["body_markdown"] = data["body_markdown"].replace(
                "Segundo a ERSE, a subida das tarifas reflete o custo de compra de gás nos mercados grossistas.",
                COPIED)

        class R:
            status_code = 200

            def json(self):
                return {"candidates": [{"content": {"parts": [{"text": _json.dumps(data, ensure_ascii=False)}]}}]}
        return R()
    return post, calls


def test_copied_passages_are_merged_and_ordered():
    from fluxo.validate import copied_passages

    src = "um dois tres quatro cinco seis sete oito nove dez onze doze treze catorze"
    text = "Inicio: um dois tres quatro cinco seis sete oito nove dez onze doze treze. Fim."
    assert copied_passages(text, src, 12) == ["um dois tres quatro cinco seis sete oito nove dez onze doze treze"]
    assert copied_passages("nada em comum aqui", src, 12) == []


def test_refused_for_copied_text_is_rewritten_and_goes_to_review(project, tmp_path):
    cfg, store, sug, _ = _erse_sug(project)
    from conftest import FIXTURES
    f = Fetcher({ERSE_PR: (FIXTURES / "erse_tarifas.html").read_text()})
    post, calls = _llm_sequence(True, False)                   # 1.º rascunho copia; a revisão corrige
    out = draft_choice(cfg, store, f, NOW, {"GEMINI_API_KEY": "k"}, sug, 1, tmp_path / "d", post=post)
    assert out["result"] == "rever" and out["revisions"] == 1 and len(calls) == 2
    prompt = calls[1]["contents"][0]["parts"][0]["text"]
    assert "TRECHOS COPIADOS" in prompt and "custos de aquisicao de gas natural" in prompt
    assert COPIED not in (tmp_path / "d" / out["path"]).read_text()


def test_rewrite_gives_up_after_two_attempts(project, tmp_path):
    cfg, store, sug, _ = _erse_sug(project)
    from conftest import FIXTURES
    f = Fetcher({ERSE_PR: (FIXTURES / "erse_tarifas.html").read_text()})
    post, calls = _llm_sequence(True, True, True)
    out = draft_choice(cfg, store, f, NOW, {"GEMINI_API_KEY": "k"}, sug, 1, tmp_path / "d", post=post)
    assert out["result"] == "recusada" and out["revisions"] == 2 and len(calls) == 3
    assert out["errors"][0].startswith("excerto copiado")


def test_unfixable_refusal_is_not_rewritten(project, tmp_path):
    from fluxo.publish import write_article
    from test_site import _news

    cfg, store, sug, _ = _erse_sug(project)
    write_article(_news(title="Tarifas reguladas de gás natural sobem 6,4% desde outubro", review="pr"), project,
                  NOW.replace(day=1))                          # o mesmo título já publicado há 3 dias
    from conftest import FIXTURES
    f = Fetcher({ERSE_PR: (FIXTURES / "erse_tarifas.html").read_text()})
    post, calls = _llm_sequence(False)
    out = draft_choice(cfg, store, f, NOW, {"GEMINI_API_KEY": "k"}, sug, 1, tmp_path / "d", post=post)
    assert out["result"] == "recusada" and out["revisions"] == 0 and len(calls) == 1
    assert any(e.startswith("artigo repetido") for e in out["errors"])
