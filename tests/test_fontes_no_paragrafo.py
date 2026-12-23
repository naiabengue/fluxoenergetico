"""Fonte primária ligada no parágrafo onde o dado aparece (roteiro, §9.2)."""
from datetime import date

from fluxo.choose import UNFIXABLE
from fluxo.config import load_config
from fluxo.datasets import Obs
from fluxo.validate import _linked_in_body, validate
from fluxo.write.data_pieces import brent_fx_piece
from fluxo.write.news import PROMPT, REVISE_PROMPT
from tests.test_linha_editorial import _ed, _evidence
from tests.test_validate import BODY, _draft

TODAY = date(2026, 10, 1)
URL = "https://www.erse.pt/x"


def _check(project, fixtures, body):
    return validate(_draft(body=body), _evidence(fixtures), _ed(project), published=[], today=TODAY)


def test_body_without_the_link_is_refused(project, fixtures):
    sem = BODY.replace(f"[ERSE]({URL})", "ERSE")
    v = _check(project, fixtures, sem)
    assert not v.ok
    assert any(e.startswith("fonte não ligada no corpo") for e in v.errors), v.errors


def test_body_with_the_link_passes(project, fixtures):
    assert _check(project, fixtures, BODY).ok


def test_the_refusal_is_correctable(project, fixtures):
    """Tem de passar pelo ciclo de reescrita, senão um esquecimento do modelo custa o dia inteiro."""
    sem = BODY.replace(f"[ERSE]({URL})", "ERSE")
    erros = [e for e in _check(project, fixtures, sem).errors if e.startswith("fonte não ligada")]
    assert erros and not any(e.startswith(UNFIXABLE) for e in erros)


def test_trailing_slash_is_tolerated():
    """Os modelos põem e tiram a barra final; não é por isso que se recusa uma peça."""
    assert _linked_in_body("texto [ERSE](https://www.erse.pt/x) texto", "https://www.erse.pt/x/")
    assert _linked_in_body("texto [ERSE](https://www.erse.pt/x/) texto", "https://www.erse.pt/x")
    assert not _linked_in_body("texto [ERSE](https://outro.pt/x) texto", "https://www.erse.pt/x")


def test_the_rewrite_knows_how_to_fix_what_the_validation_refuses():
    """Guarda simétrica: a validação exigir e o prompt da reescrita não pedir dava duas tentativas perdidas.

    É a mesma lição de 22/12, quando a validação exigia secções que o prompt já não pedia.
    """
    for texto in (PROMPT, REVISE_PROMPT):
        assert "[Nome da entidade]({url})" in texto


def test_data_pieces_link_their_sources_in_the_text():
    """Nas peças de dados a ligação é posta pelo código, não depende do modelo."""
    draft, _ = brent_fx_piece([Obs("2026-12-15", 83.33), Obs("2026-12-08", 101.36)],
                              [Obs("2026-12-18", 1.0704), Obs("2026-12-11", 1.0820)])
    for fonte in draft.sources:
        assert _linked_in_body(draft.body, fonte["url"]), fonte["name"]
