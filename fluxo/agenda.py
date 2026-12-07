"""Agenda de acompanhamento: continuidade sem repetição.

Linha editorial, secção 4.4. Guarda duas coisas distintas em `data/state/agenda.json`:

* **linhas** — por indicador acompanhado: último período publicado, comparação usada, questão em aberto e a última
  peça. Serve para reconhecer uma atualização importante e para não publicar outra vez a mesma conclusão. É escrita
  sozinha, sempre que uma peça é publicada ou fica para revisão.
* **gatilhos** — assuntos com data marcada: uma decisão anunciada para um dia, uma divulgação esperada. Quando a data
  chega, o assunto entra no email das manchetes como `agenda com data`, em vez de depender de alguém se lembrar.

Um gatilho não escolhe nem redige nada: lembra. A escolha continua a ser do proprietário.
"""
from __future__ import annotations

import unicodedata
from datetime import date
from typing import Any

NAME = "agenda"


def _norm(text: str) -> str:
    base = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode()
    return "-".join(w for w in "".join(c if c.isalnum() else " " for c in base.lower()).split())


def state(store) -> dict[str, Any]:
    data = store._state(NAME)
    data.setdefault("linhas", {})
    data.setdefault("gatilhos", [])
    return data


def _save(store, data: dict[str, Any]) -> None:
    store._save_state(NAME, data)


# ---------------------------------------------------------------------------------------------- linhas

def line_key(draft) -> str:
    """Uma linha por categoria e entidade: é o par que identifica uma série acompanhada."""
    entity = (draft.sources[0].get("name") if draft.sources else "") or "sem-fonte"
    return f"{_norm(draft.category)}/{_norm(entity)}"


def record(store, draft, when: str) -> str:
    """Registra ou atualiza a linha desta peça. Devolve a chave da linha."""
    data = state(store)
    key = line_key(draft)
    anterior = data["linhas"].get(key, {})
    data["linhas"][key] = {
        "indicador": draft.title,
        "ultimo_periodo": draft.period or anterior.get("ultimo_periodo"),
        "estatuto": draft.data_status or anterior.get("estatuto"),
        "comparacao": getattr(draft, "comparison", None) or anterior.get("comparacao"),
        "questao_aberta": getattr(draft, "open_question", None) or anterior.get("questao_aberta"),
        "ultima_peca": draft.slug,
        "data": when[:10],
        "periodos": sorted({*(anterior.get("periodos") or []), *( [draft.period] if draft.period else [] )}),
    }
    _save(store, data)
    return key


def lines(store) -> dict[str, Any]:
    return state(store)["linhas"]


def last_period(store, draft) -> str | None:
    """Último período publicado nesta linha, para o editor ver o que a peça acrescenta."""
    return (lines(store).get(line_key(draft)) or {}).get("ultimo_periodo")


# ---------------------------------------------------------------------------------------------- gatilhos

def add_trigger(store, ident: str, due_on: str, subject: str, source: str = "", note: str = "") -> dict[str, Any]:
    data = state(store)
    trigger = {"id": _norm(ident), "dispara_em": due_on[:10], "assunto": subject,
               "fonte": source, "nota": note, "estado": "aberto"}
    data["gatilhos"] = [g for g in data["gatilhos"] if g.get("id") != trigger["id"]] + [trigger]
    _save(store, data)
    return trigger


def close_trigger(store, ident: str, when: str, outcome: str = "") -> bool:
    data = state(store)
    key = _norm(ident)
    found = False
    for g in data["gatilhos"]:
        if g.get("id") == key and g.get("estado") == "aberto":
            g.update(estado="fechado", fechado_em=when[:10], resultado=outcome)
            found = True
    if found:
        _save(store, data)
    return found


def triggers(store) -> list[dict[str, Any]]:
    return state(store)["gatilhos"]


def due(store, today: date) -> list[dict[str, Any]]:
    """Gatilhos abertos cuja data já chegou, do mais antigo para o mais recente."""
    out = [g for g in triggers(store)
           if g.get("estado") == "aberto" and str(g.get("dispara_em", "")) <= today.isoformat()]
    return sorted(out, key=lambda g: str(g.get("dispara_em", "")))
