"""Quando sai uma peça de dados: pela frescura do dado, não pelo dia da semana.

Decisão do proprietário a 21/12/2026 — «sair com a maior rapidez assim que a informação esteja acessível».
A peça de 21/12 publicou o preço do Brent de 15/12 porque a rubrica saía à segunda, estivesse ou não a fonte
atualizada. O inventário mostrou que o atraso é da fonte (a série RBRTE diária da EIA chega em lotes, com
cerca de seis dias) e que o código já usava a observação mais recente que recebia: o que estava errado era o
gatilho, não o cálculo.

Agora verifica-se todos os dias úteis e publica-se quando a fonte avança — nunca duas vezes sobre o mesmo
ponto, nunca um ponto mais velho do que a janela aceite, e nunca mais do que uma vez por `min_days_between`
dias (sem isso, uma fonte que atualize diariamente, como a AGSI, daria uma peça por dia).

Estado em `data/state/data_pieces.json`, por rubrica: a data do dado publicado e quando saiu.
"""
from __future__ import annotations

from datetime import date
from typing import Any

NAME = "data_pieces"


def state(store) -> dict[str, Any]:
    return store._state(NAME)


def entry(store, piece: str) -> dict[str, Any]:
    return state(store).get(piece, {})


def record(store, piece: str, data_as_of: str | None, when: str) -> None:
    data = state(store)
    data[piece] = {"data_as_of": data_as_of, "published_at": when}
    store._save_state(NAME, data)


def due_weekdays(piece_cfg: dict[str, Any]) -> list[int]:
    """Dias em que se verifica a fonte. `weekday` fica como reserva para configurações antigas."""
    days = piece_cfg.get("check_weekdays")
    if days is None:
        wd = piece_cfg.get("weekday")
        return [wd] if wd is not None else []
    return list(days)


def should_publish(piece_cfg: dict[str, Any], last: dict[str, Any], data_as_of: str | None,
                   today: date) -> tuple[bool, str]:
    """Se a peça sai hoje, e o motivo quando não sai."""
    if not data_as_of:
        return False, "sem data de referência no dado"
    novo = date.fromisoformat(data_as_of[:10])

    idade_max = piece_cfg.get("max_data_age_days")
    if idade_max is not None and (today - novo).days > int(idade_max):
        return False, (f"dado demasiado antigo: {data_as_of} são {(today - novo).days} dias, "
                       f"acima dos {idade_max} aceites")

    anterior = last.get("data_as_of")
    if anterior:
        if novo <= date.fromisoformat(str(anterior)[:10]):
            return False, f"sem dado novo desde {anterior}"
        minimo = piece_cfg.get("min_days_between")
        saiu = last.get("published_at")
        if minimo is not None and saiu:
            dias = (today - date.fromisoformat(str(saiu)[:10])).days
            if dias < int(minimo):
                return False, f"a anterior saiu há {dias} dias (mínimo {minimo})"
    return True, f"dado de {data_as_of}"
