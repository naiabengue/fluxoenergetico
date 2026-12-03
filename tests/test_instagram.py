import re
from datetime import datetime, timezone

from PIL import Image

from fluxo.config import load_config
from fluxo.instagram.caption import make_caption
from fluxo.instagram.publish import publish_carousel, publish_enabled
from fluxo.instagram.render import render_carousel
from fluxo.instagram.select import pick_for_week

NOW = datetime(2026, 11, 17, 9, tzinfo=timezone.utc)
ART = {"title": "Armazenamento de gás: UE a 87,1% e Portugal a 94,5% da capacidade", "slug": "armazenamento-gas",
       "date": "2026-11-16", "category": "eletricidade-gas", "category_name": "Eletricidade e gás",
       "lead": "No dia de gás 14 de novembro de 2026, as reservas da UE desceram 0,87 pontos percentuais.",
       "key_points": ["UE: 87,1% da capacidade (985,2 TWh)", "Portugal: 94,5% da capacidade",
                      "Variação semanal na UE: −0,87 pontos percentuais", "Quarto ponto", "Quinto ponto"],
       "sources": [{"name": "Gas Infrastructure Europe — AGSI+", "url": "https://agsi.gie.eu/"}],
       "ai": {"used": False}, "type": "dados", "url": "/artigos/2026/11/armazenamento-gas/"}


def test_render_jpeg_1080x1350_max_slides(tmp_path):
    paths = render_carousel(ART, tmp_path, max_slides=7, site_label="fluxoenergetico.pt")
    assert 3 <= len(paths) <= 7
    for p in paths:
        with Image.open(p) as im:
            assert im.format == "JPEG" and im.size == (1080, 1350)


def test_caption_under_2200_chars(project):
    cfg = load_config(project)
    cap = make_caption(dict(ART, lead="x" * 3000), "https://fluxoenergetico.pt", cfg.editorial["instagram"]["hashtags"])
    assert len(cap) <= 2200
    assert "fluxoenergetico.pt" in cap and "Fonte: Gas Infrastructure Europe" in cap
    assert sum(1 for w in cap.split() if w.startswith("#")) <= 8


def test_caption_ai_note_only_when_text_was_not_reviewed(project):
    """Decisão de 03/12: o mínimo legal. Revista pelo Pedro (PR) → nenhum aviso; sem revisão → uma linha."""
    tags = load_config(project).editorial["instagram"]["hashtags"]
    auto = make_caption(dict(ART, type="noticia", ai={"used": True, "review": "auto"}), "https://x.pt", tags,
                        ai_images=5)
    assert auto.count("IA") == 1 and "Texto gerado com IA a partir da fonte indicada." in auto
    pr = make_caption(dict(ART, type="noticia", ai={"used": True, "review": "pr"}), "https://x.pt", tags,
                      ai_cover=True, ai_images=5)
    assert "IA" not in pr and "inteligência artificial" not in pr


def test_pick_for_week_excludes_already_posted_and_old():
    arts = [dict(ART, slug="a", date="2026-11-16", score=90), dict(ART, slug="b", date="2026-11-15", score=85),
            dict(ART, slug="c", date="2026-11-01", score=99), dict(ART, slug="d", date="2026-11-14", score=70)]
    picked = pick_for_week(arts, NOW, n=2, already_posted={"a"})
    assert [a["slug"] for a in picked] == ["b", "d"]


def test_publish_skipped_without_token(project):
    ed = load_config(project).editorial
    ed["instagram"]["auto_publish"] = True
    assert publish_enabled(ed, env={}) is False
    assert publish_enabled(ed, env={"IG_ACCESS_TOKEN": "t", "IG_USER_ID": "1"}) is True


def test_publish_carousel_calls_api_in_order():
    calls = []

    class R:
        def __init__(self, data):
            self.status_code, self._d = 200, data

        def json(self):
            return self._d

    def post(url, data=None, timeout=None):
        calls.append(("POST", url.split("/")[-1], dict(data)))
        if url.endswith("media_publish"):
            return R({"id": "final"})
        return R({"id": f"c{len(calls)}"})

    def get(url, params=None, timeout=None):
        calls.append(("GET", url.split("/")[-1], dict(params)))
        return R({"status_code": "FINISHED"})

    media_id = publish_carousel(["https://x.pt/1.jpg", "https://x.pt/2.jpg"], "legenda", "17841", "TOKEN", "v24.0",
                                post=post, get=get, sleep=lambda s: None)
    assert media_id == "final"
    assert [c[2].get("is_carousel_item") for c in calls[:2]] == ["true", "true"]
    assert calls[2][2]["media_type"] == "CAROUSEL" and calls[2][2]["children"] == "c1,c2"
    assert calls[-1][1] == "media_publish"


def test_slide_urls_follow_public_base(project):
    from fluxo.instagram.publish import slide_urls
    from fluxo.site.build import public_base

    base = public_base(load_config(project).site)
    assert base == "https://naiabengue.com/fluxoenergetico/news"
    urls = slide_urls(base, "instagram/2026-11-17/armazenamento-gas", 3)
    assert urls == [f"https://naiabengue.com/fluxoenergetico/news/instagram/2026-11-17/armazenamento-gas/slide-{i}.jpg"
                    for i in (1, 2, 3)]


def _emojis(text):
    return [c for c in text if ord(c) >= 0x1F000 or 0x2600 <= ord(c) <= 0x27BF]


def test_caption_mixed_style(project):
    ig = load_config(project).editorial["instagram"]
    cap = make_caption(dict(ART, lead="y" * 3000), "https://naiabengue.com/fluxoenergetico/news", ig["hashtags"],
                       style=ig)
    lines = cap.split("\n")
    assert lines[0].endswith(ART["title"]) and len(_emojis(lines[0])) <= 1
    assert 1 <= len(_emojis(cap)) <= 3
    assert sum(1 for l in lines if l.startswith("• ")) == 4
    assert ig["cta_caption"] in cap
    assert cap.index(ig["cta_caption"]) < cap.index("Fonte:")
    assert "naiabengue.com/fluxoenergetico/news (ligação na bio)" in cap
    assert len(cap) <= 2200 and sum(1 for w in cap.split() if w.startswith("#")) <= 8


def test_caption_has_no_ai_image_note(project):
    ig = load_config(project).editorial["instagram"]
    cap = make_caption(ART, "https://x.pt", ig["hashtags"], style=ig, ai_cover=True, ai_images=5)
    assert "gerada por IA" not in cap and "geradas por IA" not in cap


def test_closing_slide_has_cta_above_link_and_no_emoji(project):
    from fluxo.instagram.render import closing_lines

    ig = load_config(project).editorial["instagram"]
    news = dict(ART, type="noticia", ai={"used": True, "review": "auto"})
    texts = [t for _, t in closing_lines(news, ig["cta_slide"])]
    assert texts[0] == ig["cta_slide"]
    assert "Ligação na bio" in texts                                  # sem o endereço (decisão de 03/12)
    assert not any("naiabengue" in t or "http" in t for t in texts)
    assert not any("IA" in t or "inteligência artificial" in t for t in texts)
    assert not _emojis(" ".join(texts))


class _R:
    def __init__(self, data, code=200):
        self.status_code, self._d = code, data

    def json(self):
        return self._d


def test_publish_carousel_uses_unified_login_host():
    urls = []

    def post(url, data=None, timeout=None):
        urls.append(url)
        return _R({"id": "final" if url.endswith("media_publish") else f"c{len(urls)}"})

    def get(url, params=None, timeout=None):
        urls.append(url)
        return _R({"status_code": "FINISHED"})

    publish_carousel(["https://x.pt/1.jpg", "https://x.pt/2.jpg"], "legenda", "17841", "TOKEN", "v24.0",
                     post=post, get=get, sleep=lambda s: None, host="https://graph.facebook.com")
    assert urls and all(u.startswith("https://graph.facebook.com/v24.0/") for u in urls)


def test_graph_host_comes_from_config(project):
    from fluxo.instagram.publish import graph_host

    ed = load_config(project).editorial
    assert graph_host(ed) == "https://graph.facebook.com"          # apps novas da Meta: login unificado
    ed["instagram"]["login"] = "instagram"
    assert graph_host(ed) == "https://graph.instagram.com"


def test_check_account_reads_username_and_hides_token():
    from fluxo.instagram.publish import check_account

    seen = {}

    def get(url, params=None, timeout=None):
        seen.update(url=url, params=params)
        return _R({"id": "17841", "username": "fluxoenergetico.pt"})

    assert check_account("17841", "TOKEN", "v24.0", "https://graph.facebook.com", get=get) == "fluxoenergetico.pt"
    assert seen["url"] == "https://graph.facebook.com/v24.0/17841"
    bad = lambda url, params=None, timeout=None: _R({"error": {"message": "Invalid OAuth access token", "code": 190}}, 400)
    try:
        check_account("17841", "TOKEN", "v24.0", "https://graph.facebook.com", get=bad)
        raise AssertionError("devia falhar")
    except RuntimeError as e:
        assert "TOKEN" not in str(e) and "190" in str(e)


def test_unified_login_token_is_not_refreshed(project, tmp_path, monkeypatch, capsys):
    from fluxo import cli

    monkeypatch.setenv("IG_ACCESS_TOKEN", "TOKEN")
    out = tmp_path / "ig_token"
    rc = cli.main(["refresh-ig-token", "--root", str(project), "--out", str(out)])
    assert rc == 0 and not out.exists()
    assert "não expira" in capsys.readouterr().out


def _drawn_texts(monkeypatch):
    """Todo o texto que o código desenha nos diapositivos (verificar o que se escreve, não por OCR)."""
    from PIL import ImageDraw
    drawn = []
    real = ImageDraw.ImageDraw.text

    def spy(self, xy, text, *a, **k):
        drawn.append(text)
        return real(self, xy, text, *a, **k)
    monkeypatch.setattr(ImageDraw.ImageDraw, "text", spy)
    return drawn


def test_slides_have_no_counter_url_or_ai_badge(tmp_path, monkeypatch):
    """Decisões de 03/12: sem contador «1/5», sem endereço no rodapé, sem selo «Imagem gerada por IA»."""
    drawn = _drawn_texts(monkeypatch)
    pic = Image.new("RGB", (1024, 1024), (90, 90, 90))
    news = dict(ART, type="noticia", ai={"used": True, "review": "pr"})
    paths = render_carousel(news, tmp_path, 7, "naiabengue.com/fluxoenergetico/news",
                            cover_image=pic, point_images=[pic] * 5)
    assert drawn and not any(re.fullmatch(r"\d+/\d+", t.strip()) for t in drawn)
    assert not any("naiabengue" in t or "fluxoenergetico" in t for t in drawn)
    assert not any("IA" in t or "inteligência artificial" in t for t in drawn)
    assert "Ligação na bio" in drawn
    from fluxo.instagram.render import XMP_AI
    with Image.open(paths[1]) as im:
        assert im.info.get("xmp") == XMP_AI                          # a marca técnica (IPTC) mantém-se


def test_unreviewed_ai_text_gets_one_short_note_on_the_cover_only(tmp_path, monkeypatch):
    drawn = _drawn_texts(monkeypatch)
    news = dict(ART, type="noticia", ai={"used": True, "review": "auto"})
    render_carousel(news, tmp_path, 7, "x")
    assert [t for t in drawn if "IA" in t] == ["Texto gerado com IA"]
