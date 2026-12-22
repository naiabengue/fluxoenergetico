"""Redigir a manchete escolhida no email (ou a da reserva do meio-dia) e registar a escolha.

Até policy.review_email_until (31/01/2027) a notícia vai para validação (pedido de revisão); depois, o Pedro deixa
de aprovar (decisão de 03/12/2026) e a escolha basta: publica-se se passar a validação automática.
Nunca gera imagens: a imagem do tema e o carrossel só se fazem depois de aprovada/publicada (instagram.yml).
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable, Mapping

import requests

from . import suggest
from .calendar_pt import is_business_day, lisbon_date
from .config import Config
from . import agenda
from .article_types import always_review
from .article_types import classify as classify_article_type
from .publish import slugify, write_article
from .visuals import attach as attach_visual
from .review import RE_TOKEN, token_hash
from .scoring import score
from .sourcetext import source_text
from .themes import classify
from .validate import copied_passages, validate, visible_text
from .write.news import Refused as DraftRefused
from .write.news import draft_news, revise_news

# Erros que NÃO se corrigem reescrevendo o rascunho: o artigo é repetido, a fonte não serve ou não há texto para
# verificar — reescrever não muda nada disso. A lista é a dos impedimentos, e não a dos erros corrigíveis, de
# propósito: assim uma verificação nova nasce corrigível, sem depender de alguém se lembrar de a inscrever. Foi esse
# esquecimento que, a 07/12/2026, deixou as seis verificações de significado sem uma única reescrita (as recusas de
# 09, 14, 17 e 18/12 saíram por email com revisions=0).
UNFIXABLE = ("artigo repetido", "sem fonte primária", "texto da fonte insuficiente", "texto da fonte indisponível",
             "categoria desconhecida", "fonte desconhecida")

RE_DAY = re.compile(r"^\d{4}-\d\d-\d\d$")


class Refused(Exception):
    """Escolha recusada antes de redigir (ligação inválida, expirada, já escolhida…): nada foi alterado."""


def review_until(editorial: dict[str, Any]) -> date | None:
    until = editorial["policy"].get("review_email_until")
    return date.fromisoformat(str(until)) if until else None


def needs_review(editorial: dict[str, Any], today: date, draft=None) -> bool:
    """Se a peça escolhida vai para revisão humana em vez de publicar.

    Duas razões independentes, por esta ordem:

    1. **A classe da peça** (§9.5 do roteiro, acatada a 21/12/2026): temas regulatórios, decisões
       públicas e incidentes de segurança exigem sempre revisão — também depois de
       `review_email_until` e também com `auto_publish_news`. É a regra que substitui a data.
    2. **A data**, enquanto `review_email_until` não for retirada: até lá, tudo vai a revisão.
    """
    if always_review(editorial, draft):
        return True
    if editorial["policy"].get("auto_publish_news"):
        return False
    until = review_until(editorial)
    return until is not None and today <= until


def check_choice(sug: dict[str, Any] | None, n: int, token: str | None, today: date, link_days: int) -> dict[str, Any]:
    """A manchete n, se a escolha for válida. token=None só para a reserva (lançada pelo relógio, sem email)."""
    if not sug:
        raise Refused("não há manchetes para esse dia")
    if not 1 <= n <= len(sug.get("slots", [])):
        raise Refused("manchete inexistente")
    entry = sug["slots"][n - 1]
    if entry.get("empty"):
        raise Refused("esse lugar não teve manchete")
    done = (sug.get("chosen") or {}).get(str(n))
    if done:
        when = str(done.get("at", ""))
        raise Refused(f"já escolhida{(' às ' + _hhmm(when)) if when else ''}")
    if token is not None:
        if not RE_TOKEN.match(token or ""):
            raise Refused("código com formato inválido")
        if token_hash(token) not in (sug.get("hashes") or {}).get(str(n), []):
            raise Refused("esta ligação não corresponde a esta manchete (usa a ligação do email)")
        age = (today - date.fromisoformat(sug["date"])).days
        if age > link_days:
            raise Refused(f"ligação expirada (vale {link_days} dias)")
    return entry


def _hhmm(iso: str) -> str:
    try:
        from zoneinfo import ZoneInfo

        return datetime.fromisoformat(iso).astimezone(ZoneInfo("Europe/Lisbon")).strftime("%H:%M")
    except (ValueError, KeyError):
        return iso[11:16]


def pick_reserve(sug: dict[str, Any] | None, today: date) -> int | None:
    """Reserva do meio-dia: só em dia útil e sem nenhuma escolha hoje. A manchete de energia (PT ou UE) mais bem
    pontuada; sem energia, a mais bem pontuada de qualquer lugar."""
    if not sug or not is_business_day(today) or sug.get("chosen"):
        return None
    pool = suggest.available(sug)
    energy = [s for s in pool if s["theme"].startswith("energia")]
    best = max(energy or pool, key=lambda s: s.get("score") or 0, default=None)
    return best["n"] if best else None


def draft_choice(cfg: Config, store, fetcher, now: datetime, env: Mapping[str, str], sug: dict[str, Any], n: int,
                 drafts_dir: Path, post: Callable = requests.post) -> dict[str, Any]:
    """Redige a manchete n. Devolve {"result": rever | publicar | recusada | falhou, "title", "item_id", "slug",
    "path", "errors", "source", "score"}. Escreve o artigo em drafts_dir (o workflow copia-o para o sítio certo)."""
    ed = cfg.editorial
    entry = sug["slots"][n - 1]
    out: dict[str, Any] = {"result": "falhou", "title": entry.get("title_pt") or entry.get("title", ""),
                           "item_id": entry.get("item_id"), "slug": None, "path": None, "errors": [],
                           "source": entry.get("url"), "score": entry.get("score"), "n": n}
    days = ed.get("suggestions", {}).get("lookback_days", 7) + ed["policy"].get("choice_link_days", 3) + 2
    item = next((it for it in store.recent_items(days=days, now=now) if it.id == entry.get("item_id")), None)
    if item is None:
        out.update(result="recusada", errors=["o item já não está nos dados recolhidos"])
        return out
    try:
        src = cfg.source(item.source_id)
    except KeyError:
        out.update(result="recusada", errors=["fonte desconhecida"])
        return out
    min_chars = ed.get("suggestions", {}).get("min_source_chars", 600)
    text = source_text(fetcher, src, item.url, min_chars)
    if len(text) < min_chars:
        out.update(result="recusada", errors=["texto da fonte indisponível"])
        return out
    try:
        draft = draft_news(item.to_dict(), src, text, ed, env=env, post=post)
    except DraftRefused as why:
        out.update(result="recusada", errors=[str(why)])
        return out
    if draft is None:
        from . import llm

        out["errors"] = list(dict.fromkeys(llm.USAGE["errors"])) or ["a IA não respondeu"]
        return out                                       # falhou: o Pedro pode voltar a escolher
    th = classify(item, src, ed)
    draft.score = score(item, src, ed, now, theme=th).total
    draft.slug = slugify(draft.title)
    published = store.published_articles()
    v = validate(draft, text, ed, published, today=now.date())
    # Uma escolha não tem «candidato seguinte»: se a verificação recusar por algo que se corrige (sobretudo frases
    # copiadas da fonte), a IA reescreve só isso, até validation.max_revisions vezes (03/12/2026).
    revisions = 0
    while not v.ok and revisions < int(ed["validation"].get("max_revisions", 2)) \
            and not any(e.startswith(UNFIXABLE) for e in v.errors):
        revisions += 1
        copied = copied_passages(visible_text(draft), text, int(ed["validation"]["max_copied_words"]))
        fixed = revise_news(draft, text, list(v.errors), copied, ed, env=env, post=post)
        if fixed is None:
            break
        draft = fixed
        draft.slug = slugify(draft.title)
        v = validate(draft, text, ed, published, today=now.date())
    out["title"] = draft.title
    out["revisions"] = revisions
    if not v.ok:
        out.update(result="recusada", errors=list(v.errors))
        return out
    draft.article_type = classify_article_type(draft, ed)
    review = needs_review(ed, lisbon_date(now), draft)
    motivo = always_review(ed, draft)
    if motivo:
        out["revisao_obrigatoria"] = motivo
    out["article_type"] = draft.article_type
    draft.ai["review"] = "pr" if review else "auto"
    # Visual informativo a partir dos valores verificados. Se a especificação não se sustentar, é descartada e a
    # peça segue sem gráfico: a falta de um visual não inviabiliza a peça, um visual inventado inviabilizaria.
    avisos = attach_visual(draft, text, drafts_dir)
    if avisos:
        out["avisos"] = avisos
    agenda.record(store, draft, now.isoformat())
    path = write_article(draft, drafts_dir, now)
    out.update(result="rever" if review else "publicar", slug=draft.slug,
               path=str(path.relative_to(drafts_dir)))
    return out


def record_choice(root: Path | str, day: str, n: int, status: str, when: str, pr: int | None = None,
                  title: str = "", item_id: str | None = None, slug: str | None = None,
                  hashes: dict[str, list[str]] | None = None) -> None:
    """Regista a escolha no ficheiro do dia e marca o item como tratado. Idempotente (lê o ficheiro atual, junta).
    Com `falhou` (IA sem resposta) só junta os hashes: o Pedro pode voltar a escolher a mesma manchete."""
    from .store import Store

    sug = suggest.load(root, day)
    if sug is None:
        raise Refused(f"não há manchetes para {day}")
    known = sug.setdefault("hashes", {})
    for k, hs in (hashes or {}).items():
        cur = known.setdefault(str(k), [])
        cur.extend(h for h in hs if h not in cur)
        del cur[:-suggest.KEEP_HASHES]
    if status in ("rever", "publicar", "recusada"):
        sug.setdefault("chosen", {})[str(n)] = {"at": when, "status": status, "pr": pr, "title": title,
                                                 "item_id": item_id, "slug": slug}
        if item_id:
            decision = {"rever": "rever", "publicar": "publicar"}.get(status, "rejeitado: escolha recusada")
            Store(root).mark_processed(item_id, decision, when)
    suggest.save(root, sug)


def write_result(path: Path | str, result: dict[str, Any]) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
