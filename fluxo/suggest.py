"""Manchetes diárias: até 6 sugestões, só de Portugal e da UE, para o Pedro escolher no email das 8h30.

Ficheiro do dia: data/sugestoes/AAAA-MM-DD.json
  {"date", "built_at", "emailed_at",
   "slots": [{"n", "theme", "label", "empty", ...item...}],
   "hashes": {"n": [sha256 dos códigos das ligações «Escolher»]},     ← o código em si nunca fica no repositório
   "chosen": {"n": {"at", "status", "pr", "title", "item_id", "slug"}}}

Sem IA de redação: escolhe por pontuação e confirma que o texto da fonte se lê (página ou feed oficial). Uma só
chamada de IA traduz os títulos e os resumos; se falhar, ficam os originais.
"""
from __future__ import annotations

import json
import secrets
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping

import requests

from .calendar_pt import lisbon_date
from .config import Config
from . import agenda
from .dedup import cluster
from .gates import admissible
from .llm import generate_json
from .review import token_hash
from .scoring import score
from .sourcetext import source_text
from .themes import THEMES, classify, slots
from .write.news import document_label, source_label

KEEP_HASHES = 20


def path_for(root: Path | str, day: str) -> Path:
    return Path(root) / "data" / "sugestoes" / f"{day}.json"


def load(root: Path | str, day: str) -> dict[str, Any] | None:
    p = path_for(root, day)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def save(root: Path | str, sug: dict[str, Any]) -> Path:
    p = path_for(root, sug["date"])
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(sug, ensure_ascii=False, indent=1), encoding="utf-8")
    return p


def _shown_not_chosen(previous: dict[str, Any] | None) -> set[str]:
    if not previous:
        return set()
    chosen = {c.get("item_id") for c in (previous.get("chosen") or {}).values()}
    return {s["item_id"] for s in previous.get("slots", []) if not s.get("empty") and s["item_id"] not in chosen}


def ranked_candidates(cfg: Config, store, now: datetime,
                      refused: dict[str, list[dict[str, Any]]] | None = None,
                      ) -> dict[str, list[tuple[float, Any, Any, Any]]]:
    """Por tema: [(pontuação, Theme, Item, Source)], o melhor de cada acontecimento, do mais forte para o mais fraco
    (camada B de economia antes da A).

    Só entram candidatos **admissíveis** (fluxo/gates.py): a pontuação não compensa a falta de âmbito, de novidade ou
    de evidência. Quando `refused` é dado, os inadmissíveis ficam lá registados por tema, para o lugar vazio poder
    dizer o motivo."""
    ed = cfg.editorial
    sug_cfg = ed.get("suggestions", {})
    processed = store.processed()
    pool = []
    for it in store.recent_items(days=sug_cfg.get("lookback_days", 7), now=now):
        if it.id in processed:
            continue
        try:
            src = cfg.source(it.source_id)
        except KeyError:
            continue
        if not src.enabled:
            continue
        th = classify(it, src, ed)
        if th is None:
            continue
        sc = score(it, src, ed, now, theme=th)
        if sc.blocked:
            continue
        verdict = admissible(it, src, ed, theme=th)
        if not verdict.ok:
            if refused is not None:
                refused.setdefault(th.key, []).append(
                    {"item_id": it.id, "title": it.title, "codigo": verdict.determinant,
                     "codigos": list(verdict.codes), "motivo": verdict.reason, "score": sc.total})
            continue
        pool.append((sc.total, th, it, src))
    pool.sort(key=lambda t: t[0], reverse=True)
    best = [g[0] for g in cluster(pool, ed["scoring"]["cluster_similarity"], key=lambda t: t[2].title)]
    out: dict[str, list] = {k: [] for k in THEMES}
    for cand in best:
        out.setdefault(cand[1].key, []).append(cand)
    for k in out:
        out[k].sort(key=lambda t: (t[1].layer != "A", t[0]), reverse=True)   # B (ou energia) antes de A
    return out


def short(text: str, limit: int = 220) -> str:
    """Resumo curto para o email: corta no fim de uma palavra, com «…» (nunca a meio de uma palavra)."""
    text = " ".join((text or "").split())
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(",;:.") + "…"


def _entry(n: int, theme: str, cand=None, text_chars: int = 0,
           refusal: dict[str, Any] | None = None) -> dict[str, Any]:
    """Uma entrada da ficha da proposta. Um lugar vazio leva sempre o motivo: código da porta que falhou, quando
    houve candidatos inadmissíveis, ou «sem candidato» quando não havia nenhum."""
    e: dict[str, Any] = {"n": n, "theme": theme, "label": THEMES.get(theme, theme), "empty": cand is None}
    if cand is None:
        e["codigo_motivo"] = (refusal or {}).get("codigo") or "SEM-CANDIDATO"
        e["motivo"] = (refusal or {}).get("motivo") or "sem candidato elegível nos últimos dias"
        if refusal:
            e["recusado"] = {k: refusal[k] for k in ("title", "codigos") if k in refusal}
        return e
    total, th, it, src = cand
    label, channel = document_label(src, it.url)
    e.update(item_id=it.id, source_id=src.id, source_name=source_label(src), url=it.url, title=it.title,
             title_pt=it.title, summary=short(it.summary, 300), summary_pt=short(it.summary), published=it.published,
             lang=src.lang, score=total, layer=th.layer, text_chars=text_chars,
             estado="pronta",
             # Canal de descoberta, documento consultado e entidade responsável são três coisas distintas
             # (linha editorial, secção 6): o feed não torna o destino uma fonte primária.
             canal_descoberta=channel or source_label(src), documento=label, entidade=src.institution)
    return e


def build_suggestions(cfg: Config, store, fetcher, now: datetime,
                      previous: dict[str, Any] | None = None) -> dict[str, Any]:
    """Um item por lugar, ainda não tratado, cujo texto da fonte se lê. Os mostrados ontem e não escolhidos vão
    para o fim da fila (só voltam se o lugar ficasse vazio). Os dois lugares do mesmo tema levam itens diferentes."""
    ed = cfg.editorial
    sug_cfg = ed.get("suggestions", {})
    min_chars = sug_cfg.get("min_source_chars", 600)
    max_checks = sug_cfg.get("max_checks_per_slot", 4)
    stale = _shown_not_chosen(previous)
    refused: dict[str, list[dict[str, Any]]] = {}
    ranked = ranked_candidates(cfg, store, now, refused)
    for k in ranked:
        ranked[k].sort(key=lambda t: t[2].id in stale)          # estável: mantém a ordem dentro de cada grupo
    used: set[str] = set()
    entries = []
    for n, theme in enumerate(slots(ed), start=1):
        chosen, chars, checks = None, 0, 0
        thin: dict[str, Any] | None = None
        for cand in ranked.get(theme, []):
            it, src = cand[2], cand[3]
            if it.id in used:
                continue
            if checks >= max_checks:
                break
            checks += 1
            used.add(it.id)                                     # testado: não volta a ser testado noutro lugar
            chars = len(source_text(fetcher, src, it.url, min_chars))
            if chars >= min_chars:
                chosen = cand
                break
            thin = {"title": it.title, "codigo": "SEM-EVIDÊNCIA", "codigos": ["SEM-EVIDÊNCIA"],
                    "motivo": f"texto da fonte insuficiente ({chars} caracteres)"}
        # Lugar vazio: o motivo é o do candidato mais forte que foi recusado, ou «sem candidato».
        reason = thin or next(iter(sorted(refused.get(theme, []), key=lambda r: -(r.get("score") or 0))), None)
        entries.append(_entry(n, theme, chosen, chars if chosen else 0, reason))

    # Gatilhos cuja data chegou: assuntos com data marcada entram no email como «agenda com data», em vez de
    # dependerem de alguém se lembrar (linha editorial, secção 4.4).
    vencidos = [{**g, "estado": "agenda com data"} for g in agenda.due(store, lisbon_date(now))]

    return {"date": lisbon_date(now).isoformat(), "built_at": now.isoformat(), "emailed_at": None,
            "agenda": vencidos,
            "slots": entries, "hashes": {}, "chosen": {}}


TRANSLATE_SYSTEM = """Traduzes títulos e resumos de notícias de energia e economia para português europeu (norma de
Portugal). Mantém todos os números, datas, nomes e siglas exatamente como estão. Não acrescentes factos nem
opiniões. Responde só com JSON válido."""


def translate(sug: dict[str, Any], editorial: dict[str, Any], env: Mapping[str, str] | None = None,
              post: Callable = requests.post) -> dict[str, Any]:
    """Uma chamada para todas as manchetes que não estão em português; se a IA falhar, ficam os originais."""
    todo = [s for s in sug["slots"] if not s.get("empty") and s.get("lang") != "pt"]
    if not todo:
        return sug
    payload = [{"n": s["n"], "titulo": s["title"], "resumo": s.get("summary", "")} for s in todo]
    prompt = ("Traduz para português europeu. O resumo tem no máximo 160 caracteres (encurta se for preciso, sem "
              "inventar). Devolve {\"itens\": [{\"n\": ..., \"titulo\": ..., \"resumo\": ...}]}.\n\n"
              + json.dumps(payload, ensure_ascii=False))
    try:
        data = generate_json(TRANSLATE_SYSTEM, prompt, editorial["llm"], env=env, post=post)
    except Exception:              # nunca impede o email
        data = None
    by_n = {int(x.get("n", 0)): x for x in (data or {}).get("itens", []) if isinstance(x, dict)}
    for s in todo:
        t = by_n.get(s["n"])
        if not t:
            continue
        if isinstance(t.get("titulo"), str) and t["titulo"].strip():
            s["title_pt"] = " ".join(t["titulo"].split())[:200]
        if isinstance(t.get("resumo"), str):
            s["summary_pt"] = " ".join(t["resumo"].split())[:200]
    return sug


def available(sug: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Manchetes que ainda se podem escolher (não vazias e não escolhidas)."""
    if not sug:
        return []
    chosen = sug.get("chosen") or {}
    return [s for s in sug.get("slots", []) if not s.get("empty") and str(s["n"]) not in chosen]


def issue_choice_links(sug: dict[str, Any], base_url: str, ns: list[int] | None = None) -> dict[int, str]:
    """Um código novo por manchete: guarda o SHA-256 em sug["hashes"] e devolve {n: ligação}. Por omissão, todas as
    que ainda se podem escolher. As ligações de emails anteriores continuam válidas (guardam-se 20 por manchete)."""
    ns = ns if ns is not None else [s["n"] for s in available(sug)]
    links: dict[int, str] = {}
    hashes = sug.setdefault("hashes", {})
    for n in ns:
        token = secrets.token_urlsafe(24)
        known = hashes.setdefault(str(n), [])
        known.append(token_hash(token))
        del known[:-KEEP_HASHES]
        links[n] = f"{base_url}?d={sug['date']}&n={n}&t={token}"
    return links


def coverage(root: Path | str, days: int, today) -> dict[str, int]:
    """Por tema: em quantos dos últimos `days` dias houve pelo menos uma manchete (auditoria)."""
    from datetime import timedelta

    out = {k: 0 for k in THEMES}
    for i in range(days):
        sug = load(root, (today - timedelta(days=i)).isoformat())
        if not sug:
            continue
        for k in {s["theme"] for s in sug.get("slots", []) if not s.get("empty")}:
            out[k] = out.get(k, 0) + 1
    return out


def now_utc() -> datetime:
    return datetime.now(timezone.utc)
