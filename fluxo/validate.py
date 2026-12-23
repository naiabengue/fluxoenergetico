"""Validação bloqueante: um artigo só é publicado se passar todas as verificações de erro."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from .dedup import similarity, strip_accents
from .models import Draft

NUM = re.compile(r"(?<![\w.,])(\d{1,3}(?:[  .,]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?)(?![\w])")
MONTHS_PT = ("janeiro|fevereiro|março|marco|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro")
# Abreviaturas para as datas curtas dos títulos das peças de dados («15 dez.»): sem isto, o dia era
# lido como um número sem correspondência na fonte e a peça era recusada.
MONTHS_ABR_PT = "jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez"
DAY_OF_MONTH = re.compile(rf"^\s*(de\s+)?({MONTHS_PT}|{MONTHS_ABR_PT})\b", re.I)
MULTIPLIERS = [(re.compile(r"^\s*mil\s+milh(ões|oes)"), 1e9), (re.compile(r"^\s*milh(ões|ão|oes|ao)"), 1e6),
               (re.compile(r"^\s*mil\b"), 1e3), (re.compile(r"^\s*(billion|bn)\b", re.I), 1e9),
               (re.compile(r"^\s*(million|mn)\b", re.I), 1e6)]


@dataclass
class Validation:
    ok: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _interpret(token: str, lang: str) -> set[float]:
    t = token.replace(" ", " ")
    out: set[float] = set()
    if lang in ("pt", "any"):
        try:
            out.add(float(t.replace(" ", "").replace(".", "").replace(",", ".")))
        except ValueError:
            pass
    if lang in ("en", "any"):
        try:
            out.add(float(t.replace(" ", "").replace(",", "")))
        except ValueError:
            pass
    return out


def _decimals(token: str, lang: str) -> int:
    sep = "," if lang == "pt" else "."
    m = re.search(rf"\{sep}(\d+)$", token)
    return len(m.group(1)) if m and not re.search(r"\d{3}$", token[: m.start()] or "x") or (m and len(m.group(1)) != 3) else 0


def number_tokens(text: str) -> list[tuple[str, str]]:
    """Lista (token, texto seguinte) para cada número."""
    return [(m.group(1), text[m.end(): m.end() + 25]) for m in NUM.finditer(text)]


def number_values(text: str, lang: str = "pt") -> set[float]:
    values: set[float] = set()
    for token, after in number_tokens(text):
        vals = _interpret(token, lang)
        values |= vals
        for rx, mult in MULTIPLIERS:
            if rx.match(after):
                values |= {v * mult for v in vals}
                break
    return values


def _norm_words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", strip_accents(text.lower()))


def _shingles(words: list[str], n: int) -> set[tuple[str, ...]]:
    return {tuple(words[i:i + n]) for i in range(max(0, len(words) - n + 1))}


def copied_passages(text: str, evidence: str, n: int) -> list[str]:
    """Trechos de `text` (minúsculas, sem acentos) que repetem ≥ n palavras seguidas da fonte, já juntos quando se
    sobrepõem, pela ordem em que aparecem. Servem para pedir à IA que reescreva só essas frases."""
    words = _norm_words(text)
    src = _shingles(_norm_words(evidence), n)
    hit = [False] * len(words)
    for i in range(max(0, len(words) - n + 1)):
        if tuple(words[i:i + n]) in src:
            for j in range(i, i + n):
                hit[j] = True
    out, cur = [], []
    for w, h in zip(words, hit):
        if h:
            cur.append(w)
        elif cur:
            out.append(" ".join(cur))
            cur = []
    if cur:
        out.append(" ".join(cur))
    return out


def visible_text(draft: Draft) -> str:
    return "\n".join([draft.title, draft.lead, draft.body, *draft.key_points])


def headings(body: str) -> list[str]:
    return [ln.strip().lstrip("#").strip() for ln in body.splitlines() if ln.strip().startswith("#")]


def section_text(body: str, heading: str) -> str | None:
    """Texto da secção cujo cabeçalho começa por `heading`; None se a secção não existir."""
    want = _norm_text(heading)
    inside, out = False, []
    for ln in body.splitlines():
        if ln.strip().startswith("#"):
            if inside:
                break
            inside = bool(want) and _norm_text(ln.lstrip("#")).startswith(want)
            continue
        if inside:
            out.append(ln)
    return "\n".join(out).strip() if inside else None


def _same_period(a: str | None, b: Any) -> bool:
    """False só quando os dois períodos são conhecidos e diferentes.

    Acompanhar o mesmo indicador num período novo não é repetição (decisão de 03/12/2026). Quando um dos períodos é
    desconhecido — artigos antigos não o registam — mantém-se a recusa anterior, por prudência."""
    x, y = _norm_text(a or ""), _norm_text(str(b or ""))
    return not (x and y and x != y)


def _linked_in_body(body: str, url: str) -> bool:
    """Se o corpo tem uma ligação Markdown para este endereço (§9.2).

    Tolera a barra final, que os modelos põem e tiram. O corpo é só prosa — a lista de fontes do fim vive em
    `draft.sources` e é montada pelo renderizador —, por isso qualquer ligação encontrada aqui está dentro do texto.
    """
    alvo = url.rstrip("/")
    return f"]({alvo})" in body or f"]({alvo}/)" in body


def required_sections(draft, editorial: dict[str, Any]) -> list[str]:
    """Secções exigidas a esta peça, pelo tipo que moldou o prompt (§9.3).

    Conta o tipo previsto, e não o final: foi com as secções do previsto que a IA escreveu. Os dois divergem
    muitas vezes, sobretudo com fontes em inglês, e exigir as do final recusava a peça por obedecer ao prompt.

    Sem entrada para o tipo, cai na lista geral de `validation.required_sections`, que é o comportamento
    anterior a 23/12/2026. As duas listas são configuração: a do tipo tem de acompanhar a estrutura que o
    prompt pede, senão a peça é recusada por seguir as instruções que recebeu.
    """
    por_tipo = editorial.get("article_types", {}).get("required_sections", {})
    tipo = (draft.ai or {}).get("article_type_previsto") or getattr(draft, "article_type", "") or ""
    if tipo in por_tipo:
        return list(por_tipo[tipo])
    return list(editorial.get("validation", {}).get("required_sections", []))


def _norm_text(text: str) -> str:
    return " ".join(_norm_words(text))


def _hits_any(text: str, terms: list[str]) -> bool:
    norm = _norm_text(text)
    return any(_norm_text(t) in norm for t in terms if str(t).strip())


def _as_date(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


MONTHS = ("janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro "
          "trimestre semestre").split()
# A peça é em português, a fonte está na língua em que foi publicada (BCE, Eurostat, ACER e Comissão em inglês).
# Procurar «novembro» num texto que diz «November» recusava sempre, por construção (09, 17 e 18/12/2026). Os números
# já eram comparados com lang="any"; as palavras não eram.
MONTHS_ANY = {"janeiro": "january", "fevereiro": "february", "marco": "march", "abril": "april", "maio": "may",
              "junho": "june", "julho": "july", "agosto": "august", "setembro": "september", "outubro": "october",
              "novembro": "november", "dezembro": "december", "trimestre": "quarter", "semestre": "half"}


def _universe_terms(entry: Any) -> tuple[str, list[str]]:
    """Uma entrada de `universe_phrases` é a frase, ou {frase: [equivalentes na língua da fonte]}."""
    if isinstance(entry, dict):
        frase, sinonimos = next(iter(entry.items()))
        return str(frase), [str(frase), *(str(x) for x in (sinonimos or []))]
    return str(entry), [str(entry)]


def _period_tokens(period: str) -> list[str]:
    """Meses, trimestres e anos de um período, para confirmar que a fonte o refere."""
    words = _norm_words(period)
    return [w for w in words if w in MONTHS or (w.isdigit() and len(w) == 4)]


def _pp_values(text: str) -> set[str]:
    """Valores expressos em pontos percentuais: não são percentagens e não se trocam."""
    pattern = r"(\d+(?:[.,]\d+)?)\s*(?:pontos?\s+percentuais?|p\.?\s?p\.?)"
    return {m.group(1).replace(".", ",") for m in re.finditer(pattern, text, flags=re.IGNORECASE)}


def _grounded(token: str, source_values: set[float], allowed_years: set[int]) -> bool:
    vals = _interpret(token, "pt")
    if not vals:
        return True
    v = next(iter(vals))
    if v.is_integer() and 1990 <= v <= 2040 and int(v) in allowed_years:
        return True
    d = _decimals(token, "pt")
    return any(abs(round(sv, d) - v) < 1e-9 or abs(sv - v) < 1e-9 for sv in source_values)


def validate(draft: Draft, evidence: str, editorial: dict[str, Any], published: list[dict[str, Any]],
             today: date | None = None) -> Validation:
    cfg = editorial["validation"]
    today = today or date.today()
    errors: list[str] = []
    warnings: list[str] = []
    kind_cfg = cfg["data" if draft.kind == "dados" else "news"]

    # 1. Estrutura mínima
    if not (cfg["title_min_chars"] <= len(draft.title) <= cfg["title_max_chars"]):
        errors.append(f"título com {len(draft.title)} caracteres (limites {cfg['title_min_chars']}–{cfg['title_max_chars']})")
    if not (kind_cfg["min_body_chars"] <= len(draft.body) <= kind_cfg["max_body_chars"]):
        errors.append(f"corpo com {len(draft.body)} caracteres (limites {kind_cfg['min_body_chars']}–{kind_cfg['max_body_chars']})")
    # Corpo curto só com contexto (decisão de 23/12/2026): a fonte tabular dá uma peça curta, não uma lista de números.
    elif draft.kind == "noticia" and len(draft.body) < kind_cfg.get("context_below_chars", 0):
        contexto = len(section_text(draft.body, "Contexto") or "")
        if contexto < kind_cfg["min_context_chars"]:
            errors.append(f"corpo curto sem contexto: com menos de {kind_cfg['context_below_chars']} caracteres, a "
                          f"secção «Contexto» tem de ter pelo menos {kind_cfg['min_context_chars']} (tem {contexto}), "
                          "só com o que a fonte sustenta")
    if not draft.lead.strip():
        errors.append("falta o lead")
    if not (cfg["min_key_points"] <= len(draft.key_points) <= cfg["max_key_points"]):
        errors.append(f"{len(draft.key_points)} pontos-chave (esperado {cfg['min_key_points']}–{cfg['max_key_points']})")
    if draft.category not in editorial["categories"]:
        errors.append(f"categoria desconhecida: {draft.category}")

    # 2. Fonte primária obrigatória (bloqueio)
    if not draft.sources or not all(s.get("url", "").startswith("http") for s in draft.sources):
        errors.append("sem fonte primária com ligação")
    if len(evidence.strip()) < 200:
        errors.append("texto da fonte insuficiente para verificar o artigo")

    visible = visible_text(draft)

    # 3. Todos os números têm de existir na fonte
    source_values = number_values(evidence, lang="any")
    allowed_years = {today.year} | {int(v) for v in source_values if v.is_integer() and 1990 <= v <= 2040}
    if draft.event_date:
        allowed_years.add(int(draft.event_date[:4]))
    bad = []
    for token, after in number_tokens(visible):
        if DAY_OF_MONTH.match(after) or after.startswith((".º", ".ª", "º", "ª")):
            continue
        if not _grounded(token, source_values, allowed_years):
            bad.append(token)
    if bad:
        errors.append("números sem correspondência na fonte: " + ", ".join(sorted(set(bad))))

    # 4. Originalidade: nenhum excerto longo copiado
    n = cfg["max_copied_words"]
    copied = _shingles(_norm_words(visible), n) & _shingles(_norm_words(evidence), n)
    if copied and draft.kind != "dados":
        errors.append("excerto copiado da fonte: \"" + " ".join(sorted(copied)[0]) + "\"")

    # 5. Factos com evidência literal na fonte (notícias)
    if draft.kind == "noticia":
        # 5a. Secções obrigatórias e relevância atribuída (linha editorial, secção 8.3).
        found = [_norm_text(h) for h in headings(draft.body)]
        for required in required_sections(draft, editorial):
            if not any(h.startswith(_norm_text(required)) for h in found):
                errors.append(f"falta a secção obrigatória «{required}»")
        # 5b. Fonte primária ligada dentro do texto, não só na lista do fim (roteiro, §9.2).
        primaria = (draft.sources[0].get("url") if draft.sources else "") or ""
        if primaria and cfg.get("require_source_link_in_body", True) and not _linked_in_body(draft.body, primaria):
            errors.append("fonte não ligada no corpo: a ligação para o documento consultado tem de estar no "
                          "parágrafo onde o dado aparece pela primeira vez")
        relevance = section_text(draft.body, cfg.get("relevance_heading", "Porque importa"))
        if relevance:
            markers = cfg.get("attribution_markers", [])
            if markers and not _hits_any(relevance, markers):
                errors.append("relevância sem atribuição: a secção «"
                              + cfg.get("relevance_heading", "Porque importa")
                              + "» afirma relevância sem indicar quem a sustenta (retirar a secção ou atribuí-la)")
        if len(draft.facts) < 2:
            errors.append("menos de 2 factos com evidência")
        norm_src = _norm_text(evidence)
        for f in draft.facts:
            ev = _norm_text(f.get("evidence", ""))
            if not ev or ev not in norm_src:
                errors.append("evidência não encontrada na fonte: " + f.get("evidence", "")[:80])

    # 6. Linguagem proibida
    low = visible.lower()
    for phrase in cfg.get("forbidden_phrases", []):
        if phrase.lower() in low:
            errors.append(f"expressão não permitida: {phrase}")

    # 6b. Significado: período, estatuto do dado, unidade, universo e geografia (linha editorial, secção 8.4).
    if draft.kind == "noticia":
        texto = visible_text(draft)
        if draft.period:
            fonte_norm = _norm_text(evidence)
            falta = [w for w in _period_tokens(draft.period)
                     if w not in fonte_norm and MONTHS_ANY.get(w, w) not in fonte_norm]
            if falta:
                errors.append(f"período «{draft.period}» não corresponde à fonte (sem {', '.join(falta)})")
        status = _norm_text(draft.data_status or "")
        hedged = [_norm_text(s) for s in cfg.get("status_requiring_hedge", [])]
        if status and status in hedged and not _hits_any(texto, cfg.get("hedge_markers", [])):
            errors.append(f"estatuto «{draft.data_status}» sem marca no texto: uma previsão, meta ou estimativa "
                          "tem de ser escrita como tal")
        if status == "observado" and _hits_any(texto, cfg.get("forecast_markers", [])):
            errors.append("estatuto «observado» num texto que apresenta previsão, meta ou cenário")
        soltos = sorted(_pp_values(texto) - _pp_values(evidence))
        if soltos:
            errors.append("pontos percentuais sem correspondência na fonte: " + ", ".join(soltos))
        for entry in cfg.get("universe_phrases", []):
            frase, termos = _universe_terms(entry)
            if _norm_text(frase) in _norm_text(texto) \
                    and not any(_norm_text(t) in _norm_text(evidence) for t in termos):
                errors.append(f"universo «{frase}» não aparece na fonte: não trocar produção por consumo, "
                              "continente por país, nem mercado regulado por liberalizado")
        geo = editorial.get("geo", {})
        termos = [*geo.get("pt_keywords", []), *geo.get("eu_keywords", []),
                  *geo.get("pt_acronyms", []), *geo.get("eu_acronyms", [])]
        if cfg.get("geo_required") and termos and not _hits_any(texto, termos):
            errors.append("sem referência a Portugal, à União Europeia ou à Europa no texto")
        # A antiguidade de um ato não demonstra ausência de novidade, mas exige o desenvolvimento identificado.
        janela = int(cfg.get("development_window_days", 0) or 0)
        acontecimento = _as_date(draft.event_date)
        if janela and acontecimento and (today - acontecimento).days > janela:
            esperado = _norm_text("desenvolvimento posterior a um ato anterior")
            if _norm_text(draft.change or "") != esperado:
                errors.append(f"o acontecimento é de {draft.event_date}, há "
                              f"{(today - acontecimento).days} dias: identifica o desenvolvimento posterior que o "
                              "torna notícia, ou propõe a peça como contexto")

    # 7. Repetição de artigo recente
    window = timedelta(days=editorial["scoring"].get("duplicate_window_days", 30))
    for art in published:
        try:
            d = date.fromisoformat(str(art.get("date", ""))[:10])
        except ValueError:
            continue
        if (today - d <= window and similarity(art.get("title", ""), draft.title) >= 0.6
                and _same_period(draft.period, art.get("period"))):
            errors.append(f"artigo repetido de \"{art['title']}\" ({d.isoformat()})")

    if draft.ai.get("used") and not draft.ai.get("model"):
        warnings.append("modelo de IA não registado")
    return Validation(ok=not errors, errors=errors, warnings=warnings)
