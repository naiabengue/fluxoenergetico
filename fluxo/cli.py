"""Linha de comandos: python -m fluxo <comando>."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

from .config import load_config, require_exclusions


def _now() -> datetime:
    return datetime.now(timezone.utc)


def format_summary(summary: dict) -> list[str]:
    """Linhas legíveis para o registo do GitHub Actions: o quê, e porquê quando algo ficou de fora."""
    c = summary["collect"]
    llm_info = summary.get("llm", {})
    lines = [f"Recolha: {c['new']} novos, {c['dup']} repetidos, {c['ok']} fontes ok, {c['failed']} com erro",
             f"Publicados: {len(summary['published'])} | Para revisão: {len(summary['review'])} | "
             f"Rejeitados: {len(summary['rejected'])} | IA: {llm_info.get('calls', 0)} pedidos"]
    for name, outcome in summary.get("data_pieces", {}).items():
        lines.append(f"Peça de dados {name}: {outcome}")
    for p in summary["published"]:
        lines.append(f"Publicado ({p['kind']}): {p['title']}")
    for r in summary["review"]:
        lines.append(f"Para revisão ({r['kind']}): {r['title']}")
    for r in summary["rejected"]:
        lines.append(f"Rejeitado ({r['kind']}): {r['title']} — {'; '.join(r.get('errors', [])) or 'sem motivo'}")
    for e in summary.get("image_log", []):
        lines.append(f"Imagem: {e}")
    for e in dict.fromkeys(llm_info.get("errors", [])):
        lines.append(f"IA: {e}")
    for e in summary["errors"]:
        lines.append(f"Aviso: {e}")
    return lines


def cmd_daily(args) -> int:
    from .http import Fetcher
    from .pipeline import run_daily

    cfg = load_config(args.root)
    require_exclusions(cfg)
    pieces = args.data.split(",") if args.data else "auto"
    if args.catch_up:
        pieces = []          # tentativa extra: só notícias; as peças de dados já correram de manhã
    summary = run_daily(cfg, Fetcher(), _now(), os.environ, Path(args.drafts), data_pieces=pieces,
                        catch_up=args.catch_up)
    if args.summary:
        Path(args.summary).parent.mkdir(parents=True, exist_ok=True)
        Path(args.summary).write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n".join(format_summary(summary)))
    return 0


def cmd_build(args) -> int:
    from .site.build import build_site, build_with_subdir

    cfg = load_config(args.root)
    if args.subdir:
        report = build_with_subdir(cfg, Path(args.out), args.subdir)
        where = f"{args.out}/{args.subdir.strip('/')} (com redirecionamento na raiz)"
    else:
        report = build_site(cfg, Path(args.out))
        where = args.out
    print(f"Site gerado em {where}: {report['articles']} artigos, {report['pages']} páginas ({report['base']})")
    return 0


def cmd_audit(args) -> int:
    from .audit import run_audit
    from .http import Fetcher

    report = run_audit(load_config(args.root), Fetcher(), _now())
    bad = [k for k, r in report.items() if r["enabled"] and r["status"] != "ok"]
    print(f"{len(report)} fontes testadas; com problemas (ativas): {', '.join(bad) or 'nenhuma'}")
    return 0


def _article_for_ig(cfg, a):
    a = dict(a)
    a["category_name"] = cfg.editorial["categories"].get(a.get("category"), {}).get("name", "")
    return a


def _build_carousel(cfg, a, out_dir: Path, model: str | None = None) -> tuple[list[Path], str, dict]:
    """Imagens do tema (se ativas) + diapositivos + legenda. Devolve (ficheiros, legenda, resumo das imagens)."""
    from .instagram.caption import make_caption
    from .instagram.images import images_enabled, make_images
    from .instagram.render import carousel_points, render_carousel
    from .site.build import public_base

    ig = cfg.editorial["instagram"]
    base = public_base(cfg.site)
    # Desde 03/12/2026 também as notícias podem ter um gráfico construído a partir de valores verificados
    # (fluxo/visuals.py), e não só as peças de dados: se existe, entra no carrossel.
    chart = cfg.root / "content" / a["chart"] if a.get("chart") else None
    chart = chart if chart and chart.is_file() else None
    n_points = len(carousel_points(a, ig.get("max_slides", 7), chart=chart is not None))
    cover = None
    hero = cfg.root / "content" / a["image"] if a.get("image") else None
    if hero is not None and hero.is_file():      # a imagem do artigo no site serve de capa (já foi verificada)
        from PIL import Image
        with Image.open(hero) as im:
            cover = im.convert("RGB")
    imgs = make_images(a, n_points, cfg.editorial, os.environ, model=model, cover=cover) \
        if images_enabled(cfg.editorial, os.environ) else None
    paths = render_carousel(a, out_dir, ig.get("max_slides", 7), base.replace("https://", ""),
                            cover_image=imgs.cover if imgs else None, style=ig,
                            point_images=imgs.points if imgs else None, chart_path=chart)
    count = imgs.count if imgs else 0
    caption = make_caption(a, base, ig["hashtags"], style=ig,
                           ai_cover=bool(imgs and imgs.cover is not None and count == 1), ai_images=count)
    (out_dir / "legenda.txt").write_text(caption, encoding="utf-8")
    info = {"ai_images": count, "model": imgs.model if imgs else None, "brief": imgs.brief if imgs else None,
            "scenes": imgs.scenes if imgs else [], "log": imgs.log if imgs else ["imagens IA desligadas ou sem CF_*"]}
    return paths, caption, info


def instagram_due(editorial: dict, today) -> tuple[bool, str]:
    """Há carrossel hoje? Dia da semana em instagram.weekdays (0 = segunda) e, nos dias úteis, sem feriados."""
    from .calendar_pt import is_business_day

    days = editorial["instagram"].get("weekdays", [0, 1, 2, 3, 4])
    if today.weekday() not in days:
        return False, "dia sem carrossel (instagram.weekdays)"
    if set(days) <= {0, 1, 2, 3, 4} and not is_business_day(today):
        return False, "feriado em Lisboa"
    return True, ""


def _prepare_carousel(cfg, store, state, a) -> None:
    a = _article_for_ig(cfg, a)
    folder = f"instagram/{_now():%Y-%m-%d}/{a['slug']}"
    paths, _, info = _build_carousel(cfg, a, cfg.root / "content" / folder)
    state[a["slug"]] = {"prepared": _now().isoformat(), "folder": folder, "slides": len(paths), "media_id": None,
                        "ai_cover": info["ai_images"] > 0, "ai_images": info["ai_images"], "image_model": info["model"]}
    store.save_instagram_state(state)
    for line in info["log"]:
        print(f"  imagens: {line}")
    print(f"Carrossel preparado: content/{folder} ({len(paths)} imagens, {info['ai_images']} com imagem IA)")


def cmd_instagram(args) -> int:
    """Com --slug: o carrossel das notícias acabadas de aprovar/publicar (lançado pelo workflow da aprovação ou da
    escolha). Sem --slug: recuperação das 9h40 — artigos publicados nos últimos dias ainda sem carrossel (peças de
    dados, carrosséis que falharam por quota). Desde 03/12/2026 nunca escolhe uma notícia por pontuação."""
    from .calendar_pt import lisbon_date
    from .instagram.select import recovery_picks
    from .store import Store

    cfg = load_config(args.root)
    store = Store(cfg.root)
    state = store.instagram_state()
    ig = cfg.editorial["instagram"]
    published = store.published_articles()
    if args.slug:
        wanted = [s for s in args.slug.split(",") if s.strip()]
        picks = [a for s in wanted for a in published if a.get("slug") == s.strip()]
        for s in wanted:
            if not any(a.get("slug") == s for a in picks):
                print(f"::warning::Artigo não encontrado no site: {s}")
        picks = [a for a in picks if a["slug"] not in state]
    else:
        today = lisbon_date(_now())
        due, why = instagram_due(cfg.editorial, today)
        if not due and not args.force:
            print(f"Hoje não há carrossel: {why}. Para publicar na mesma, usar --force (caixa «forçar» no workflow).")
            return 0
        picks = recovery_picks(published, today, set(state), days=ig.get("recovery_days", 3),
                               limit=ig.get("max_per_run", 2))
    # Uma peça cujo visual de dados não foi possível construir não é «pronta para os dois canais»: segue no site,
    # mas não vai ao Instagram com uma apresentação que perde o essencial (linha editorial, secção 10).
    pendentes = [a for a in picks if a.get("visual_pendente")]
    for a in pendentes:
        state[a["slug"]] = {"skip": "visual de dados por resolver", "decided": _now().isoformat()}
        print(f"::warning::{a['slug']}: visual de dados por resolver; não vai ao Instagram.")
    if pendentes:
        store.save_instagram_state(state)
    picks = [a for a in picks if not a.get("visual_pendente")]
    if not picks:
        print("Nenhum artigo novo para o Instagram.")
        return 0
    for a in picks:
        try:
            _prepare_carousel(cfg, store, state, a)
        except Exception as e:      # um carrossel que falha não impede os outros nem a publicação do site
            print(f"::warning::Carrossel de {a.get('slug')} não preparado: {e.__class__.__name__}: {e}")
    return 0


def cmd_instagram_skip(args) -> int:
    """Nunca publicar este artigo no Instagram (decisão do proprietário). Fica no estado com o motivo, por isso a
    recuperação das 9h40 e o --slug passam-no à frente; o site não muda."""
    from .store import Store

    store = Store(args.root)
    state = store.instagram_state()
    for slug in [s.strip() for s in args.slug.split(",") if s.strip()]:
        if state.get(slug, {}).get("media_id"):
            print(f"{slug}: já está publicado no Instagram (media_id {state[slug]['media_id']}); nada a fazer.")
            continue
        state[slug] = {"skip": args.reason, "decided": _now().isoformat()}
        print(f"{slug}: não vai ao Instagram ({args.reason}).")
    store.save_instagram_state(state)
    return 0


def cmd_article_image(args) -> int:
    """Imagem do tema no topo das notícias indicadas, gerada depois de aprovadas/publicadas (03/12/2026).
    Peças de dados e artigos que já têm imagem ficam como estão; sem CF_* ou se falhar, segue sem imagem."""
    from .instagram.images import article_images_enabled, make_article_image, save_article_image
    from .publish import update_front_matter
    from .store import Store

    cfg = load_config(args.root)
    if not article_images_enabled(cfg.editorial, os.environ):
        print("Imagens dos artigos desligadas ou sem CF_*: nada a fazer.")
        return 0
    arts = {a.get("slug"): a for a in Store(cfg.root).published_articles()}
    for slug in [s.strip() for s in args.slug.split(",") if s.strip()]:
        a = arts.get(slug)
        if a is None:
            print(f"::warning::Artigo não encontrado: {slug}")
            continue
        if a.get("type") not in cfg.editorial.get("article_images", {}).get("kinds", ["noticia"]) or a.get("image"):
            print(f"Sem imagem nova para {slug} (peça de dados ou já tem imagem).")
            continue
        art = _article_for_ig(cfg, a)
        try:
            im, log = make_article_image(art, cfg.editorial, os.environ)
        except Exception as e:      # nunca impede a publicação
            im, log = None, [f"erro inesperado ({e.__class__.__name__})"]
        for line in log:
            print(f"  imagem: {line}")
        if im is None:
            print(f"Sem imagem para {slug}: segue sem imagem.")
            continue
        rel = f"media/{str(a.get('date', ''))[:10].replace('-', '')}-{slug[:60]}.jpg"
        save_article_image(im, cfg.root / "content" / rel)
        update_front_matter(cfg.root / a["path"], image=rel)
        print(f"Imagem gerada: content/{rel}")
    return 0


def cmd_instagram_preview(args) -> int:
    """Gera um carrossel de teste noutra pasta: não mexe no estado, não publica, não grava em content/."""
    from PIL import Image

    from .instagram.select import pick_for_week
    from .store import Store

    cfg = load_config(args.root)
    arts = Store(cfg.root).published_articles()
    if args.slug:
        arts = [a for a in arts if a.get("slug") == args.slug]
    else:
        arts = pick_for_week(arts, _now(), n=1, days=30)
    if not arts:
        print(f"Artigo não encontrado: {args.slug or '(nenhum nos últimos 30 dias)'}")
        return 1
    a = _article_for_ig(cfg, arts[0])
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    paths, _, info = _build_carousel(cfg, a, out, model=args.model or None)
    (out / "imagens.json").write_text(json.dumps({"slug": a["slug"], **info}, ensure_ascii=False, indent=2),
                                      encoding="utf-8")
    thumbs = [Image.open(p).resize((360, 450)) for p in paths]      # folha de contacto para ver tudo de uma vez
    sheet = Image.new("RGB", (360 * len(thumbs) + 10 * (len(thumbs) - 1), 450), (255, 255, 255))
    for i, t in enumerate(thumbs):
        sheet.paste(t, (i * 370, 0))
    sheet.save(out / "folha.jpg", "JPEG", quality=85)
    print(f"Teste: {a['slug']} — modelo {info['model']}, cenas por {info['brief']}, "
          f"{info['ai_images']}/{len(paths)} diapositivos com imagem IA")
    for scene in info["scenes"]:
        print(f"  cena: {scene}")
    for line in info["log"]:
        print(f"  imagens: {line}")
    return 0


def cmd_instagram_publish(args) -> int:
    from .instagram.publish import graph_host, publish_carousel, publish_enabled, slide_urls
    from .site.build import public_base
    from .store import Store

    cfg = load_config(args.root)
    if not publish_enabled(cfg.editorial, os.environ):
        print("Publicação automática desligada ou sem credenciais: publicar manualmente (ver docs/MANUAL.md).")
        return 0
    store = Store(cfg.root)
    state = store.instagram_state()
    base = public_base(cfg.site)
    for slug, info in state.items():
        if info.get("media_id") or info.get("skip"):
            continue
        urls = slide_urls(base, info["folder"], info["slides"])
        for _ in range(20):   # espera que o GitHub Pages sirva as imagens
            if requests.head(urls[0], timeout=20).status_code == 200:
                break
            time.sleep(30)
        caption = (cfg.root / "content" / info["folder"] / "legenda.txt").read_text(encoding="utf-8")
        info["media_id"] = publish_carousel(urls, caption, os.environ["IG_USER_ID"], os.environ["IG_ACCESS_TOKEN"],
                                            cfg.editorial["instagram"].get("api_version", ""),
                                            host=graph_host(cfg.editorial))
        info["published"] = _now().isoformat()
        print(f"Publicado no Instagram: {slug} ({info['media_id']})")
    store.save_instagram_state(state)
    return 0


def cmd_instagram_check(args) -> int:
    from .instagram.publish import check_account, graph_host

    cfg = load_config(args.root)
    user = check_account(os.environ["IG_USER_ID"], os.environ["IG_ACCESS_TOKEN"],
                         cfg.editorial["instagram"].get("api_version", ""), graph_host(cfg.editorial))
    print(f"Token válido para a conta @{user}.")
    return 0


def cmd_refresh_token(args) -> int:
    from .instagram.publish import refresh_token

    cfg = load_config(args.root)
    if cfg.editorial["instagram"].get("login", "unified") == "unified":
        print("Login unificado: o token de utilizador de sistema não expira; nada a renovar.")
        return 0
    token, expires = refresh_token(os.environ["IG_ACCESS_TOKEN"])
    print(f"::add-mask::{token}")
    Path(args.out).write_text(token, encoding="utf-8")
    print(f"Token renovado; válido por {expires // 86400} dias.")
    return 0


def cmd_notify_review(args) -> int:
    from . import notify
    from .notify import email_due, review_digest, seconds_until

    cfg = load_config(args.root)
    today = _now().date()
    if not args.test and not email_due(cfg.editorial, today):
        print("Fora do período de revisão por email: nada a enviar.")
        return 0
    need = ["GITHUB_REPOSITORY", "GITHUB_TOKEN", "SMTP_USER", "SMTP_PASSWORD", "REVIEW_EMAIL_TO"]
    if missing := [k for k in need if not os.environ.get(k)]:
        print("Sem configuração de email (" + ", ".join(missing) + "): nada a enviar.")
        return 0
    repo = os.environ["GITHUB_REPOSITORY"]
    headers = {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "Accept": "application/vnd.github+json"}
    r = requests.get(f"https://api.github.com/repos/{repo}/pulls",
                     params={"state": "open", "per_page": 50}, timeout=30, headers=headers)
    r.raise_for_status()
    prs = notify.review_prs(r.json())
    links: dict[int, str] = {}
    html = None
    policy = cfg.editorial["policy"]
    if prs and policy.get("approve_url"):
        from .review import fetch_articles, issue_links

        links = issue_links(prs, policy["approve_url"], repo, headers)
        html = notify.review_html(prs, today, links, fetch_articles(prs, repo, headers))
    digest = review_digest(prs, today, links)
    if digest is None and not args.test:
        digest = _no_news_digest(args.root, repo, headers)
    if digest is None and args.test:
        until = cfg.editorial["policy"].get("review_email_until", "—")
        digest = (f"Fluxo Energético: teste do aviso de revisão ({today:%d/%m/%Y})",
                  "Teste: o aviso diário está configurado.\n\nTodos os dias às 8h30 (Lisboa), até "
                  f"{until}, recebes aqui a ligação para cada notícia à espera de revisão. "
                  "Se um dia útil ficar sem notícia, recebes um aviso com o motivo; ao fim de semana, "
                  "sem notícias por rever, não há email.\n\n— Fluxo Energético (mensagem automática)")
    if digest is None:
        print("Nenhuma notícia à espera de revisão: sem email hoje.")
        return 0
    if args.wait:
        time.sleep(seconds_until(_now(), args.at))
    to = notify.recipients(os.environ["REVIEW_EMAIL_TO"], policy.get("review_email_cc"))
    if html and digest[0].startswith("Fluxo Energético: teste"):
        html = None                                    # o teste sem notícias leva só texto
    notify.send_email(*digest, os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"], to, html=html)
    print(f"Email enviado para {len(to)} endereço(s): {digest[0]}"
          + (f" | {len(links)} com botão de aprovação" if links else ""))
    return 0


def cmd_review_decision(args) -> int:
    """Lançado pela página de aprovação (Apps Script): confirma o código e faz merge ou fecha o pedido."""
    from .review import Refused, decide

    token = os.environ.get("APPROVE_TOKEN", "")
    print(f"::add-mask::{token}" if token else "Sem código.")
    repo = os.environ["GITHUB_REPOSITORY"]
    headers = {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "Accept": "application/vnd.github+json"}
    edits = None
    if args.action == "modificar":
        import base64

        try:
            edits = json.loads(base64.b64decode(os.environ.get("APPROVE_EDIT", "")).decode("utf-8"))["artigos"]
        except (ValueError, KeyError, TypeError) as e:
            print(f"::error::Pedido #{args.pr} não alterado: alteração ilegível ({e})")
            return 1
    slugs: list[str] = []
    if args.action in ("aprovar", "modificar"):
        from .review import article_paths

        try:
            slugs = [Path(p).stem for p in article_paths(repo, int(args.pr), headers)]
        except (requests.RequestException, ValueError) as e:
            print(f"::warning::Não foi possível ler os artigos do pedido #{args.pr}: {e}")
    try:
        result = decide(repo, int(args.pr), token, args.action, headers, edits=edits)
    except (Refused, ValueError) as e:
        print(f"::error::Pedido #{args.pr} não alterado: {e}")
        return 1
    done = {"aprovar": "aprovado e integrado", "modificar": "alterado, aprovado e integrado"}
    print(f"Pedido #{args.pr}: {done.get(args.action, 'rejeitado e fechado')}.")
    if out := os.environ.get("GITHUB_OUTPUT"):
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"merged={'true' if result == 'merged' else 'false'}\n")
            f.write(f"slugs={','.join(slugs) if result == 'merged' else ''}\n")
    return 0


def _no_news_digest(root: str, repo: str, headers: dict[str, str]) -> tuple[str, str] | None:
    """Num dia útil sem notícia publicada nem enviada para revisão, um aviso com o motivo; senão None."""
    from .calendar_pt import is_business_day, lisbon_date
    from .notify import no_news_alert
    from .pipeline import news_today
    from .store import Store

    now = _now()
    today = lisbon_date(now)
    store = Store(root)
    if not is_business_day(today) or news_today(store.processed(), now.date().isoformat()):
        return None
    runs_today = [r for r in store.runs(limit=10) if lisbon_date(datetime.fromisoformat(r["started"])) == today]
    failed: list[dict] = []
    try:
        r = requests.get(f"https://api.github.com/repos/{repo}/actions/workflows/diario.yml/runs",
                         params={"created": f">={today.isoformat()}", "per_page": 20}, timeout=30, headers=headers)
        r.raise_for_status()
        failed = sorted((w for w in r.json().get("workflow_runs", []) if w.get("conclusion") == "failure"),
                        key=lambda w: w["created_at"])
    except requests.RequestException as e:      # o aviso segue na mesma, só sem as ligações
        print(f"Não foi possível ler as execuções do diário: {e}")
    return no_news_alert(today, runs_today[-1] if runs_today else None, failed, repo)


def cmd_release_review(args) -> int:
    """O pedido de revisão não abriu: liberta as notícias do dia para a tentativa seguinte as voltar a redigir."""
    from .store import Store

    path = Path(args.summary)
    if not path.exists():
        print("Sem resumo da execução: nada a libertar.")
        return 0
    summary = json.loads(path.read_text(encoding="utf-8"))
    ids = [r["id"] for r in summary.get("review", []) if r.get("id")]
    freed = Store(args.root).release_review(ids)
    titles = {r.get("id"): r["title"] for r in summary.get("review", [])}
    for i in freed:
        print(f"Libertada para a tentativa seguinte: {titles.get(i, i)}")
    if not freed:
        print("Nada a libertar.")
    return 0


def cmd_status(args) -> int:
    from .store import Store

    runs = Store(args.root).runs(limit=14)
    lines = ["# Estado das execuções (últimas 14)", "",
             "| Início (UTC) | Novos | Fontes com erro | Publicados | Revisão | Rejeitados | Pedidos IA |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    for r in reversed(runs):
        lines.append(f"| {r['started'][:16]} | {r['collect']['new']} | {', '.join(r.get('failed_sources', [])) or '—'} "
                     f"| {len(r['published'])} | {len(r['review'])} | {len(r['rejected'])} | {r['llm']['calls']} |")
    out = Path(args.root) / "docs" / "ESTADO.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


# ── Manchetes diárias e escolha (desenho de 30/11, revisto a 03/12/2026) ──────────────────────────────────────

def _gh() -> tuple[str, dict[str, str]] | None:
    repo, tok = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_TOKEN")
    if not repo or not tok:
        return None
    return repo, {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"}


def _output(**kw) -> None:
    for k, v in kw.items():
        print(f"{k}={v}")
    if out := os.environ.get("GITHUB_OUTPUT"):
        with open(out, "a", encoding="utf-8") as f:
            for k, v in kw.items():
                f.write(f"{k}={v}\n")


def _warn_until(editorial: dict, today):
    from datetime import date as _date

    policy = editorial["policy"]
    until = policy.get("review_email_until")
    if not until or policy.get("auto_publish_news"):
        return None
    until = _date.fromisoformat(str(until))
    days = int(policy.get("review_email_warn_days", 7))
    return until if 0 <= (until - today).days <= days else None


def cmd_notify_suggestions(args) -> int:
    """Email das 8h30: até 6 manchetes PT/UE com «Escolher» e as notícias que ainda esperam validação."""
    from datetime import timedelta

    from . import notify, suggest
    from .calendar_pt import is_business_day, lisbon_date
    from .http import Fetcher
    from .notify import email_due
    from .store import Store

    cfg = load_config(args.root)
    require_exclusions(cfg)
    ed, policy = cfg.editorial, cfg.editorial["policy"]
    now = _now()
    today = lisbon_date(now)
    day = today.isoformat()
    need = ["SMTP_USER", "SMTP_PASSWORD", "REVIEW_EMAIL_TO"]
    if missing := [k for k in need if not os.environ.get(k)]:
        print("Sem configuração de email (" + ", ".join(missing) + "): nada a enviar.")
        return 0
    sug = suggest.load(cfg.root, day)
    if sug and sug.get("emailed_at") and not args.test:
        print(f"As manchetes de hoje já foram enviadas ({sug['emailed_at'][11:16]} UTC): nada a fazer.")
        return 0
    if sug is None:
        previous = suggest.load(cfg.root, (today - timedelta(days=1)).isoformat())
        sug = suggest.build_suggestions(cfg, Store(cfg.root), Fetcher(), now, previous)
        suggest.translate(sug, ed, os.environ)
    links = suggest.issue_choice_links(sug, policy["choose_url"]) if policy.get("choose_url") else {}
    prs, review_links, articles = [], {}, {}
    gh = _gh()
    if gh and email_due(ed, today):
        repo, headers = gh
        r = requests.get(f"https://api.github.com/repos/{repo}/pulls", params={"state": "open", "per_page": 50},
                         timeout=30, headers=headers)
        r.raise_for_status()
        prs = notify.review_prs(r.json())
        if prs and policy.get("approve_url"):
            from .review import fetch_articles, issue_links

            review_links = issue_links(prs, policy["approve_url"], repo, headers)
            articles = fetch_articles(prs, repo, headers)
    to = notify.recipients(os.environ["REVIEW_EMAIL_TO"], policy.get("review_email_cc"))
    if not suggest.available(sug) and not prs:
        suggest.save(cfg.root, sug)
        if not is_business_day(today) and not args.test:
            print("Sem manchetes nem notícias por validar (fim de semana ou feriado): sem email.")
            return 0
        subject, text = notify.no_suggestions_email(today)
        html = None
    else:
        subject, text, html = notify.suggestions_email(sug, today, links, prs, review_links, articles,
                                                       _warn_until(ed, today))
    if args.test:
        subject = "[teste] " + subject
    if not args.test or not sug.get("emailed_at"):
        sug["emailed_at"] = _now().isoformat()
    suggest.save(cfg.root, sug)
    if args.out:     # o workflow grava primeiro as manchetes (com os hashes das ligações) e só depois envia
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps({"subject": subject, "text": text, "html": html}, ensure_ascii=False),
                                  encoding="utf-8")
        print(f"Email preparado: {subject} | {len(links)} manchete(s) para escolher"
              + (f", {len(prs)} pedido(s) por validar" if prs else ""))
        return 0
    notify.send_email(subject, text, os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"], to, html=html)
    print(f"Email enviado para {len(to)} endereço(s): {subject} | {len(links)} manchete(s) para escolher"
          + (f", {len(prs)} pedido(s) por validar" if prs else ""))
    return 0


def cmd_choose(args) -> int:
    """Lançado pela página «Escolher» (Apps Script) ou pela reserva do meio-dia: redige a manchete escolhida."""
    from . import llm, suggest
    from .calendar_pt import lisbon_date
    from .choose import Refused, check_choice, draft_choice, pick_reserve, write_result
    from .http import Fetcher
    from .store import Store

    cfg = load_config(args.root)
    require_exclusions(cfg)
    now = _now()
    today = lisbon_date(now)
    day = args.day or today.isoformat()
    sug = suggest.load(cfg.root, day)
    token = None if args.reserve else os.environ.get("CHOICE_TOKEN", "")
    if token:
        print(f"::add-mask::{token}")
    n = int(args.n or 0)
    if args.reserve:
        n = pick_reserve(sug, today) or 0
        if not n:
            print("Reserva: nada a fazer (fim de semana, feriado, já houve escolha hoje ou sem manchetes).")
            write_result(args.out, {"result": "nada", "day": day, "n": 0})
            _output(result="nada", n=0, slug="")
            return 0
        print(f"Reserva do meio-dia: manchete {n} ({sug['slots'][n - 1].get('title_pt')})")
    try:
        check_choice(sug, n, token, today, int(cfg.editorial["policy"].get("choice_link_days", 3)))
    except Refused as e:
        kind = "ja-escolhida" if "já escolhida" in str(e) else "invalida"
        print(f"::error::Escolha recusada: {e}")
        write_result(args.out, {"result": kind, "day": day, "n": n, "errors": [str(e)]})
        _output(result=kind, n=n, slug="")
        return 0
    llm.reset_usage()
    result = draft_choice(cfg, Store(cfg.root), Fetcher(), now, os.environ, sug, n, Path(args.drafts))
    result.update(day=day, n=n, reserve=bool(args.reserve))
    write_result(args.out, result)
    print(f"Manchete {n}: {result['result']} — {result['title']}"
          + (f" ({'; '.join(result['errors'])})" if result.get("errors") else ""))
    _output(result=result["result"], n=n, slug=result.get("slug") or "")
    return 0


def _draft_article(drafts: Path, rel: str | None) -> dict | None:
    from .store import split_front_matter

    if not rel or not (drafts / rel).exists():
        return None
    meta, body = split_front_matter((drafts / rel).read_text(encoding="utf-8"))
    return {"title": str(meta.get("title", "")), "lead": str(meta.get("lead", "")),
            "key_points": [str(k) for k in meta.get("key_points") or []], "body": body,
            "sources": meta.get("sources") or [], "score": meta.get("score"), "image_url": ""}


def cmd_prepare_choice_email(args) -> int:
    """Email que se segue a uma escolha (validar / publicada / não foi possível), com as outras manchetes."""
    from . import notify, suggest
    from .calendar_pt import lisbon_date
    from .site.build import public_base

    cfg = load_config(args.root)
    policy = cfg.editorial["policy"]
    result = json.loads(Path(args.choice).read_text(encoding="utf-8"))
    day, n = result.get("day"), int(result.get("n") or 0)
    sug = suggest.load(cfg.root, day) if day else None
    links: dict[int, str] = {}
    if sug is not None:
        if result["result"] in ("rever", "publicar", "recusada"):
            sug.setdefault("chosen", {})[str(n)] = {"status": result["result"]}   # não se oferece outra vez
        if policy.get("choose_url"):
            links = suggest.issue_choice_links(sug, policy["choose_url"])
    pr, review_link, article = None, None, _draft_article(Path(args.drafts), result.get("path"))
    gh = _gh()
    if result["result"] == "rever" and args.pr and gh:
        from .review import issue_links

        repo, headers = gh
        r = requests.get(f"https://api.github.com/repos/{repo}/pulls/{args.pr}", headers=headers, timeout=30)
        r.raise_for_status()
        pr = r.json()
        if policy.get("approve_url"):
            review_link = issue_links([pr], policy["approve_url"], repo, headers).get(pr["number"])
    url = ""
    if result["result"] == "publicar" and result.get("slug"):
        d = lisbon_date(_now())
        url = f"{public_base(cfg.site)}/artigos/{d:%Y}/{d:%m}/{result['slug']}/"
    subject, text, html = notify.choice_email(result, lisbon_date(_now()), sug, links, pr, review_link, article, url)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps({"subject": subject, "text": text, "html": html,
                                          "hashes": (sug or {}).get("hashes", {})}, ensure_ascii=False),
                              encoding="utf-8")
    print(f"Email preparado: {subject}")
    return 0


def cmd_choice_record(args) -> int:
    from .choose import record_choice

    result = json.loads(Path(args.choice).read_text(encoding="utf-8"))
    if result.get("result") not in ("rever", "publicar", "recusada", "falhou"):
        print(f"Nada a registar ({result.get('result')}).")
        return 0
    email = json.loads(Path(args.email).read_text(encoding="utf-8")) if args.email and Path(args.email).exists() else {}
    record_choice(args.root, result["day"], int(result["n"]), result["result"], _now().isoformat(),
                  pr=int(args.pr) if args.pr else None, title=result.get("title", ""), item_id=result.get("item_id"),
                  slug=result.get("slug"), hashes=email.get("hashes"))
    print(f"Escolha registada: {result['day']} #{result['n']} → {result['result']}")
    return 0


def cmd_send_email(args) -> int:
    from . import notify

    cfg = load_config(args.root)
    need = ["SMTP_USER", "SMTP_PASSWORD", "REVIEW_EMAIL_TO"]
    if missing := [k for k in need if not os.environ.get(k)]:
        print("Sem configuração de email (" + ", ".join(missing) + "): nada a enviar.")
        return 0
    if not cfg.editorial["policy"].get("review_email_cc"):
        print("::warning::Sem REVIEW_EMAIL_CC: o email segue só para o destino principal.")
    mail = json.loads(Path(args.file).read_text(encoding="utf-8"))
    to = notify.recipients(os.environ["REVIEW_EMAIL_TO"], cfg.editorial["policy"].get("review_email_cc"))
    notify.send_email(mail["subject"], mail["text"], os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"], to,
                      html=mail.get("html"))
    print(f"Email enviado para {len(to)} endereço(s): {mail['subject']}")
    return 0


def cmd_agenda(args) -> int:
    """Mostra a agenda de acompanhamento: linhas por indicador e gatilhos com data."""
    from . import agenda
    from .store import Store

    store = Store(args.root)
    linhas, gatilhos = agenda.lines(store), agenda.triggers(store)
    hoje = _now().date()
    print(f"Linhas de acompanhamento ({len(linhas)}):")
    for key, l in sorted(linhas.items()):
        print(f"  {key}")
        print(f"      último período: {l.get('ultimo_periodo') or '—'} ({l.get('estatuto') or '—'})"
              f" · última peça: {l.get('ultima_peca') or '—'} em {l.get('data') or '—'}")
        if l.get("questao_aberta"):
            print(f"      em aberto: {l['questao_aberta']}")
    abertos = [g for g in gatilhos if g.get("estado") == "aberto"]
    print(f"\nGatilhos abertos ({len(abertos)}):")
    for g in sorted(abertos, key=lambda x: str(x.get("dispara_em"))):
        quando = str(g.get("dispara_em", ""))
        marca = "VENCIDO" if quando <= hoje.isoformat() else "por vencer"
        print(f"  [{marca}] {quando} · {g.get('id')} · {g.get('assunto')}")
        if g.get("nota"):
            print(f"      {g['nota']}")
    return 0


def cmd_agenda_add(args) -> int:
    """Põe um assunto na agenda com data: quando a data chega, entra no email das manchetes."""
    from . import agenda
    from .store import Store

    g = agenda.add_trigger(Store(args.root), args.id, args.em, args.assunto, args.fonte, args.nota)
    print(f"Na agenda: {g['id']} dispara em {g['dispara_em']} — {g['assunto']}")
    return 0


def cmd_agenda_close(args) -> int:
    """Fecha um gatilho (o assunto já foi tratado ou deixou de interessar)."""
    from . import agenda
    from .store import Store

    if agenda.close_trigger(Store(args.root), args.id, _now().isoformat(), args.resultado):
        print(f"Gatilho {args.id} fechado.")
        return 0
    print(f"Gatilho {args.id} não encontrado entre os abertos.")
    return 1


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="fluxo", description="Fluxo Energético — pipeline editorial")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help_):
        sp = sub.add_parser(name, help=help_)
        sp.add_argument("--root", default=".")
        sp.set_defaults(fn=fn)
        return sp

    d = add("daily", cmd_daily, "recolha + peças de dados + notícias")
    d.add_argument("--drafts", default="drafts")
    d.add_argument("--summary", default="out/summary.json")
    d.add_argument("--data", default="", help="forçar peças: brent_fx,gas_storage")
    d.add_argument("--catch-up", action="store_true",
                   help="tentativa extra num dia útil: só procura notícia se ainda não houver nenhuma hoje")
    b = add("build", cmd_build, "gerar o site estático")
    b.add_argument("--out", default="_site")
    b.add_argument("--subdir", default="", help="gerar em <out>/<subdir> com redirecionamento na raiz (ex.: news)")
    add("audit", cmd_audit, "testar todas as fontes")
    ig = add("instagram", cmd_instagram,
             "preparar carrosséis: --slug (notícias acabadas de aprovar/publicar) ou recuperação das 9h40")
    ig.add_argument("--force", action="store_true", help="preparar mesmo num dia sem carrossel (instagram.weekdays)")
    ig.add_argument("--slug", default="", help="artigos (separados por vírgulas); vazio = recuperação")
    add("agenda", cmd_agenda, "ver a agenda de acompanhamento: linhas e gatilhos")
    aa = add("agenda-add", cmd_agenda_add, "pôr um assunto na agenda, com data")
    aa.add_argument("--id", required=True, help="identificador curto (ex.: erse-tarifas-2027)")
    aa.add_argument("--em", required=True, help="data em que entra no email (AAAA-MM-DD)")
    aa.add_argument("--assunto", required=True)
    aa.add_argument("--fonte", default="", help="onde procurar")
    aa.add_argument("--nota", default="", help="o que verificar quando a data chegar")
    ac = add("agenda-close", cmd_agenda_close, "fechar um gatilho da agenda")
    ac.add_argument("--id", required=True)
    ac.add_argument("--resultado", default="")
    sk = add("instagram-skip", cmd_instagram_skip, "nunca publicar estes artigos no Instagram")
    sk.add_argument("--slug", required=True, help="artigos, separados por vírgulas")
    sk.add_argument("--reason", default="decisão do proprietário")
    ai = add("article-image", cmd_article_image, "imagem do tema no topo das notícias indicadas (depois de aprovar)")
    ai.add_argument("--slug", required=True, help="artigos, separados por vírgulas")
    ns = add("notify-suggestions", cmd_notify_suggestions, "email das 8h30 com as manchetes do dia")
    ns.add_argument("--test", action="store_true", help="enviar mesmo que o email de hoje já tenha saído")
    ns.add_argument("--out", default="", help="preparar o email neste ficheiro em vez de o enviar (send-email)")
    ch = add("choose", cmd_choose, "redigir a manchete escolhida (código em CHOICE_TOKEN) ou a da reserva")
    ch.add_argument("--day", default="")
    ch.add_argument("--n", default="0")
    ch.add_argument("--reserve", action="store_true", help="reserva do meio-dia (sem código)")
    ch.add_argument("--drafts", default="drafts")
    ch.add_argument("--out", default="out/choice.json")
    pe = add("prepare-choice-email", cmd_prepare_choice_email, "email que se segue a uma escolha")
    pe.add_argument("--choice", default="out/choice.json")
    pe.add_argument("--drafts", default="drafts")
    pe.add_argument("--pr", default="")
    pe.add_argument("--out", default="out/email.json")
    cr = add("choice-record", cmd_choice_record, "registar a escolha no ficheiro do dia")
    cr.add_argument("--choice", default="out/choice.json")
    cr.add_argument("--email", default="out/email.json")
    cr.add_argument("--pr", default="")
    se = add("send-email", cmd_send_email, "enviar um email preparado (JSON com subject, text, html)")
    se.add_argument("--file", default="out/email.json")
    pv = add("instagram-preview", cmd_instagram_preview,
             "gerar um carrossel de teste noutra pasta (não publica nem mexe no estado)")
    pv.add_argument("--slug", default="", help="artigo; vazio = o melhor dos últimos 30 dias")
    pv.add_argument("--model", default="", help="flux-1-schnell ou flux-2-klein-4b (vazio = o da configuração)")
    pv.add_argument("--out", default="out/instagram-teste")
    add("instagram-publish", cmd_instagram_publish, "publicar carrosséis preparados (se ativo)")
    add("instagram-check", cmd_instagram_check, "confirmar que o token dá acesso à conta (não publica)")
    r = add("refresh-ig-token", cmd_refresh_token, "renovar o token do Instagram")
    r.add_argument("--out", default="out/ig_token")
    n = add("notify-review", cmd_notify_review, "email com as notícias à espera de revisão")
    n.add_argument("--wait", action="store_true", help="esperar pela hora local indicada em --at")
    n.add_argument("--at", default="08:30")
    n.add_argument("--test", action="store_true", help="enviar um email de teste mesmo sem notícias por rever")
    rd = add("review-decision", cmd_review_decision,
             "aprovar (merge), modificar e aprovar, ou rejeitar um pedido de revisão; código em APPROVE_TOKEN, "
             "alterações em APPROVE_EDIT (JSON em base64)")
    rd.add_argument("--pr", required=True)
    rd.add_argument("--action", choices=["aprovar", "rejeitar", "modificar"], default="aprovar")
    rr = add("release-review", cmd_release_review,
             "o pedido de revisão não abriu: libertar a notícia do dia para a tentativa seguinte")
    rr.add_argument("--summary", default="out/summary.json")
    add("status", cmd_status, "resumo das últimas execuções")
    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
