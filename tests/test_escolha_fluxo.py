"""Emails das manchetes, comandos da escolha e Instagram depois da aprovação/publicação (03/12/2026)."""
import json
from datetime import date, datetime, timedelta, timezone

import pytest
from PIL import Image

from fluxo import cli, notify, suggest
from fluxo.config import load_config
from fluxo.instagram.select import recovery_picks
from fluxo.store import Store
from test_suggestions import ITEMS, NOW, PAGES, Fetcher, _store

TODAY = date(2026, 12, 4)


def _built(project):
    cfg = load_config(project)
    sug = suggest.build_suggestions(cfg, _store(project, ITEMS), Fetcher(PAGES), NOW)
    links = suggest.issue_choice_links(sug, "https://x/escolher/")
    return cfg, sug, links


# ── Emails ──────────────────────────────────────────────────────────────────────────────────────────────────

def test_suggestions_email_lists_slots_with_buttons_and_no_forms(project):
    _, sug, links = _built(project)
    sug["slots"][5]["empty"] = True
    subject, text, html = notify.suggestions_email(sug, TODAY, links)
    assert subject == "Fluxo Energético: manchetes de hoje (04/12/2026)"
    labels = [html.index(l) for l in ["Energia · Portugal", "Energia · UE", "Economia da energia · Portugal"]]
    assert labels == sorted(labels) and html.count(">Escolher<") == 5 and "Sem manchete hoje" in html
    assert "<form" not in html and links[1] in text


def test_suggestions_email_shows_pending_reviews_and_deadline_warning(project):
    _, sug, links = _built(project)
    pr = {"number": 40, "title": "Revisão", "body": "- **Tarifas da ERSE**", "html_url": "https://github.com/o/r/pull/40",
          "head": {"ref": "revisao/escolha-2026-12-04-1"}}
    subject, _, html = notify.suggestions_email(sug, TODAY, links, [pr], {40: "https://x/aprovar/?pr=40&t=a"},
                                                {}, warn_until=date(2026, 12, 27))
    assert subject.endswith("· 1 por validar") and "À espera da tua validação" in html
    assert "Aprovar e publicar" in html and "termina a 27/12/2026" in html


def test_warning_only_in_the_last_week(project):
    ed = load_config(project).editorial
    ate = date.fromisoformat(ed["policy"]["review_email_until"])
    assert cli._warn_until(ed, ate - timedelta(days=8)) is None
    assert cli._warn_until(ed, ate - timedelta(days=7)) == ate
    assert cli._warn_until(ed, ate + timedelta(days=1)) is None


def test_choice_emails_carry_the_other_headlines(project):
    _, sug, links = _built(project)
    sug["chosen"] = {"1": {"status": "rever"}}
    pr = {"number": 41, "title": "Revisão", "body": "", "html_url": "https://github.com/o/r/pull/41",
          "head": {"ref": "revisao/escolha-2026-12-04-1"}}
    art = {"title": "Tarifas sobem", "lead": "Entrada.", "key_points": ["a"], "body": "## O que aconteceu\n\nTexto.",
           "sources": [{"name": "ERSE", "url": "https://erse.pt"}]}
    s, t, h = notify.choice_email({"result": "rever", "title": "Tarifas sobem"}, TODAY, sug, links, pr,
                                  "https://x/aprovar/?pr=41&t=b", art)
    assert s == "Fluxo Energético: valida a notícia — Tarifas sobem"
    assert "Aprovar e publicar" in h and "Outras manchetes de hoje" in h and h.count(">Escolher<") == 5
    assert "site e no Instagram" in h                           # ao aprovar: site + Instagram
    s, _, h = notify.choice_email({"result": "recusada", "title": "X", "errors": ["texto da fonte indisponível"]},
                                  TODAY, sug, links)
    assert "não foi possível redigir" in s and "texto da fonte indisponível" in h and "Outras manchetes" in h
    s, t, _ = notify.choice_email({"result": "publicar", "title": "Y"}, TODAY, sug, links,
                                  article_url="https://site/artigos/2026/12/y/")
    assert s == "Fluxo Energético: publicada — Y" and "https://site/artigos/2026/12/y/" in t


# ── Comandos ────────────────────────────────────────────────────────────────────────────────────────────────

class FakeSMTP:
    sent = []

    def __init__(self, *a, **k):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def login(self, *a):
        pass

    def send_message(self, msg):
        FakeSMTP.sent.append(msg)


@pytest.fixture
def mail_env(monkeypatch, project):
    FakeSMTP.sent = []
    monkeypatch.setattr(notify.smtplib, "SMTP_SSL", FakeSMTP)
    monkeypatch.setattr(notify.send_email, "__defaults__", (FakeSMTP, "smtp.gmail.com", 465, None))
    for k, v in {"SMTP_USER": "a@gmail.com", "SMTP_PASSWORD": "p", "REVIEW_EMAIL_TO": "b@x.pt"}.items():
        monkeypatch.setenv(k, v)
    for k in ("GITHUB_REPOSITORY", "GITHUB_TOKEN", "GEMINI_API_KEY", "LLM_API_KEY", "GITHUB_OUTPUT"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(cli, "_now", lambda: NOW)
    import fluxo.http
    monkeypatch.setattr(fluxo.http, "Fetcher", lambda *a, **k: Fetcher(PAGES))
    _store(project, ITEMS)
    return project


def test_notify_suggestions_sends_once_and_saves_hashes(mail_env):
    root = str(mail_env)
    assert cli.main(["notify-suggestions", "--root", root]) == 0
    assert len(FakeSMTP.sent) == 1 and "manchetes de hoje" in FakeSMTP.sent[0]["Subject"]
    saved = suggest.load(root, "2026-12-04")
    assert saved["emailed_at"] and len(saved["hashes"]) == 6
    assert cli.main(["notify-suggestions", "--root", root]) == 0           # segunda vez no mesmo dia: não reenvia
    assert len(FakeSMTP.sent) == 1


def test_choose_reserve_does_nothing_on_a_holiday(mail_env, monkeypatch, tmp_path):
    root = str(mail_env)
    cli.main(["notify-suggestions", "--root", root])
    monkeypatch.setattr(cli, "_now", lambda: datetime(2026, 12, 8, 12, tzinfo=timezone.utc))    # feriado
    out = tmp_path / "c.json"
    assert cli.main(["choose", "--root", root, "--reserve", "--out", str(out)]) == 0
    assert json.loads(out.read_text())["result"] == "nada"


def test_choose_refuses_a_wrong_code(mail_env, monkeypatch, tmp_path):
    root = str(mail_env)
    cli.main(["notify-suggestions", "--root", root])
    monkeypatch.setenv("CHOICE_TOKEN", "x" * 32)
    out = tmp_path / "c.json"
    assert cli.main(["choose", "--root", root, "--day", "2026-12-04", "--n", "1", "--out", str(out)]) == 0
    assert json.loads(out.read_text())["result"] == "invalida"
    assert cli.main(["choice-record", "--root", root, "--choice", str(out)]) == 0      # nada a registar
    assert not suggest.load(root, "2026-12-04")["chosen"]


def test_prepare_and_record_a_refused_choice(mail_env, tmp_path):
    root = str(mail_env)
    cli.main(["notify-suggestions", "--root", root])
    sug = suggest.load(root, "2026-12-04")
    choice = tmp_path / "c.json"
    choice.write_text(json.dumps({"result": "recusada", "day": "2026-12-04", "n": 2, "title": "T",
                                  "item_id": sug["slots"][1]["item_id"], "errors": ["texto da fonte indisponível"]}))
    mail = tmp_path / "m.json"
    assert cli.main(["prepare-choice-email", "--root", root, "--choice", str(choice), "--out", str(mail)]) == 0
    m = json.loads(mail.read_text())
    assert "não foi possível redigir" in m["subject"] and ">Escolher<" in m["html"]
    assert cli.main(["choice-record", "--root", root, "--choice", str(choice), "--email", str(mail)]) == 0
    after = suggest.load(root, "2026-12-04")
    assert after["chosen"]["2"]["status"] == "recusada"
    assert len(after["hashes"]["1"]) == 2                            # a ligação nova do 2.º email também vale
    assert cli.main(["send-email", "--root", root, "--file", str(mail)]) == 0
    assert FakeSMTP.sent[-1]["Subject"] == m["subject"]


# ── Instagram só depois de aprovar/publicar ──────────────────────────────────────────────────────────────────

ARTS = [{"slug": "a", "date": "2026-12-01", "datetime": "2026-12-01T06:00"},
        {"slug": "b", "date": "2026-12-03", "datetime": "2026-12-03T06:00", "score": 99},
        {"slug": "c", "date": "2026-12-04", "datetime": "2026-12-04T06:00"},
        {"slug": "d", "date": "2026-12-04", "datetime": "2026-12-04T10:00"}]


def test_recovery_picks_oldest_unposted_published_in_window():
    picks = recovery_picks(ARTS, TODAY, posted={"c"}, days=3, limit=2)
    assert [a["slug"] for a in picks] == ["b", "d"]               # nunca por pontuação; «a» já está fora da janela


def test_instagram_with_slug_prepares_only_that_article(project, monkeypatch):
    from fluxo.publish import write_article
    from test_site import WHEN, _news

    write_article(_news(title="Tarifas reguladas de gás natural sobem 6,4% desde outubro", review="pr"), project, WHEN)
    write_article(_news(title="Outra notícia aprovada sobre eletricidade em Portugal", review="pr"), project, WHEN)
    built = []
    monkeypatch.setattr(cli, "_build_carousel", lambda cfg, a, out, model=None: built.append(a["slug"]) or
                        ([out / "slide-1.jpg"], "legenda", {"ai_images": 0, "model": None, "log": []}))
    slug = next(a["slug"] for a in Store(project).published_articles() if a["title"].startswith("Outra"))
    assert cli.main(["instagram", "--root", str(project), "--slug", slug]) == 0
    assert built == [slug] and set(Store(project).instagram_state()) == {slug}
    assert cli.main(["instagram", "--root", str(project), "--slug", slug]) == 0      # já tem carrossel: não repete
    assert built == [slug]


def test_article_image_is_added_after_approval(project, monkeypatch):
    import fluxo.instagram.images as images
    from fluxo.publish import write_article
    from test_site import WHEN, _news

    write_article(_news(review="pr"), project, WHEN)
    monkeypatch.setenv("CF_ACCOUNT_ID", "a")
    monkeypatch.setenv("CF_API_TOKEN", "b")
    monkeypatch.setattr(images, "make_article_image", lambda *a, **k: (Image.new("RGB", (64, 64)), ["ok"]))
    art = Store(project).published_articles()[0]
    assert not art.get("image")
    assert cli.main(["article-image", "--root", str(project), "--slug", art["slug"]]) == 0
    again = Store(project).published_articles()[0]
    assert again["image"].startswith("media/") and (project / "content" / again["image"]).exists()
    assert again["body"].strip() == art["body"].strip() and again["ai"] == art["ai"]


def test_skipped_article_never_goes_to_instagram(project, monkeypatch):
    """03/12: o Nevada (EUA) foi aprovado antes da mudança e não deve ir ao Instagram."""
    store = Store(project)
    store.save_instagram_state({"publicado": {"media_id": "1"}})
    assert cli.main(["instagram-skip", "--root", str(project), "--slug", "nevada,publicado",
                     "--reason", "fora da UE"]) == 0
    state = Store(project).instagram_state()
    assert state["nevada"]["skip"] == "fora da UE" and state["publicado"] == {"media_id": "1"}
    arts = [{"slug": "nevada", "date": "2026-12-03"}, {"slug": "outra", "date": "2026-12-03"}]
    assert [a["slug"] for a in recovery_picks(arts, date(2026, 12, 4), set(state))] == ["outra"]
    monkeypatch.setenv("IG_ACCESS_TOKEN", "t")
    monkeypatch.setenv("IG_USER_ID", "u")
    import fluxo.instagram.publish as pub
    monkeypatch.setattr(pub, "publish_carousel", lambda *a, **k: pytest.fail("não devia publicar"))
    assert cli.main(["instagram-publish", "--root", str(project)]) == 0          # nem tenta o «skip»
