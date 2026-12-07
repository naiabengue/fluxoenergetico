"""Visual informativo de uma notícia, construído a partir de valores verificados.

Linha editorial v3, secção 9. A regra central: os valores, eixos, escalas e proporções resultam de dados confirmados
e de uma construção controlada — **nunca** da interpretação de um gerador de imagens. Por isso:

* a IA de redação propõe uma especificação (que pergunta responde, que valores, que unidade, que universo, que
  período, que fonte), não uma imagem;
* todos os valores da especificação têm de estar na fonte, com o mesmo valor, como já acontece com os números do
  texto. Um valor que não esteja na fonte **invalida o visual**, que é descartado;
* descartar o visual não invalida a peça: a falta de um gráfico não inviabiliza uma boa peça quando a informação
  fica explicada no texto.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .charts import comparison_bars, composition_bar, indicator_card, table_figure
from .validate import _grounded, number_values

QUESTION_TYPES = {"composicao", "comparacao", "cartao"}      # precisam de valores
TEXT_TYPES = {"antes_depois", "cronologia"}                  # quadro ou cronologia: texto, não gráfico
TYPES = QUESTION_TYPES | TEXT_TYPES


def _pairs(spec: dict[str, Any]) -> list[tuple[str, float]]:
    out: list[tuple[str, float]] = []
    for v in spec.get("valores") or []:
        if not isinstance(v, dict):
            continue
        try:
            out.append((str(v.get("rotulo", "")).strip(), float(v.get("valor"))))
        except (TypeError, ValueError):
            continue
    return out


def caption(spec: dict[str, Any]) -> str:
    """Fonte, período, universo e unidade acompanham sempre o visual de dados."""
    bits = [str(spec.get(k, "")).strip() for k in ("fonte", "periodo", "universo", "unidade")]
    line = " · ".join(b for b in bits if b)
    ressalva = str(spec.get("ressalva", "")).strip()
    return f"{line}\n{ressalva}" if ressalva and line else (line or ressalva)


def problems(spec: Any, evidence: str) -> list[str]:
    """Razões para não usar o visual. Vazio = pode ser construído."""
    if not isinstance(spec, dict) or not spec:
        return ["sem especificação"]
    kind = str(spec.get("tipo", "")).strip().lower()
    if kind not in TYPES:
        return [f"tipo de visual desconhecido: {kind or '(vazio)'}"]
    if not str(spec.get("fonte", "")).strip():
        return ["visual sem fonte identificada"]
    if kind in TEXT_TYPES:
        rows = [r for r in (spec.get("linhas") or []) if isinstance(r, list) and r]
        return [] if len(rows) >= 2 else ["quadro com menos de duas linhas"]
    pairs = _pairs(spec)
    if len(pairs) < 2:
        return ["menos de dois valores confirmados"]
    source_values = number_values(evidence, lang="any")
    loose = [f"{label}: {value:g}" for label, value in pairs
             if not _grounded(f"{value:g}".replace(".", ","), source_values, set())]
    if loose:
        # Nunca inventar valores para completar um gráfico: sem correspondência na fonte, não há visual.
        return ["valores sem correspondência na fonte: " + ", ".join(loose)]
    if kind == "composicao" and any(v < 0 for _, v in pairs):
        return ["uma composição não tem parcelas negativas"]
    return []


def render(spec: dict[str, Any], path: Path) -> Path:
    kind = str(spec["tipo"]).strip().lower()
    unit = str(spec.get("unidade", "") or "")
    cap = caption(spec)
    if kind in TEXT_TYPES:
        rows = [[str(c) for c in r] for r in spec["linhas"] if isinstance(r, list) and r]
        header = [str(c) for c in spec["cabecalho"]] if isinstance(spec.get("cabecalho"), list) else None
        return table_figure(rows, path, header=header, caption=cap)
    pairs = _pairs(spec)
    decimals = 0 if all(float(v).is_integer() for _, v in pairs) else 1
    if kind == "composicao":
        return composition_bar(pairs, path, unit=unit, caption=cap, decimals=decimals)
    if kind == "comparacao":
        return comparison_bars(pairs, path, unit=unit, caption=cap, decimals=decimals)
    return indicator_card(pairs, path, unit=unit, caption=cap, decimals=decimals,
                          note=str(spec.get("nota", "") or ""))


def attach(draft, evidence: str, root: Path, folder: str = "media") -> list[str]:
    """Constrói o visual do rascunho, se a especificação se sustentar. Devolve os avisos.

    Em caso de problema o visual é descartado e o rascunho segue sem ele: a peça não é inviabilizada por não haver
    gráfico, mas também não leva um gráfico que a fonte não sustenta."""
    spec = getattr(draft, "visual", None)
    if not spec:
        return []
    why = problems(spec, evidence)
    if why:
        # A peça pediu um visual de dados e não foi possível construí-lo: fica assinalada, porque o artigo e o
        # carrossel têm de transmitir a mesma mensagem e sem o visual a adaptação ao Instagram perde o essencial.
        draft.visual = None
        draft.visual_pending = True
        return ["visual descartado (" + "; ".join(why) + ")"]
    rel = f"{folder}/{draft.slug or 'grafico'}-visual.png"   # mesma convenção das peças de dados
    render(spec, Path(root) / "content" / rel)
    draft.chart = rel
    return []
