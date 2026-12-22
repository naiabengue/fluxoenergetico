"""Porta da frescura das peças de dados (decisão de 21/12/2026; fluxo/freshness.py)."""
from datetime import date

from fluxo.freshness import due_weekdays, should_publish

HOJE = date(2026, 12, 22)
CFG = {"check_weekdays": [0, 1, 2, 3, 4], "min_days_between": 5, "max_data_age_days": 10}


def test_publishes_when_the_source_moves_forward():
    ok, motivo = should_publish(CFG, {"data_as_of": "2026-12-08", "published_at": "2026-12-14"},
                                "2026-12-15", HOJE)
    assert ok and "2026-12-15" in motivo


def test_does_not_repeat_the_same_reference_point():
    ok, motivo = should_publish(CFG, {"data_as_of": "2026-12-15", "published_at": "2026-12-21"},
                                "2026-12-15", HOJE)
    assert not ok and motivo == "sem dado novo desde 2026-12-15"


def test_keeps_the_weekly_cadence_when_the_source_updates_daily():
    """Sem min_days_between, a AGSI — que atualiza todos os dias — daria uma peça por dia."""
    ok, motivo = should_publish(CFG, {"data_as_of": "2026-12-20", "published_at": "2026-12-21"},
                                "2026-12-21", HOJE)
    assert not ok and "mínimo 5" in motivo


def test_refuses_a_reference_point_that_stopped_moving():
    ok, motivo = should_publish(CFG, {}, "2026-12-01", HOJE)
    assert not ok and "demasiado antigo" in motivo


def test_first_run_publishes():
    ok, _ = should_publish(CFG, {}, "2026-12-15", HOJE)
    assert ok


def test_no_reference_date_means_no_piece():
    ok, motivo = should_publish(CFG, {}, None, HOJE)
    assert not ok and "sem data de referência" in motivo


def test_weekday_stays_as_a_fallback_for_older_config():
    assert due_weekdays({"weekday": 0}) == [0]
    assert due_weekdays({"check_weekdays": [0, 2]}) == [0, 2]
    assert due_weekdays({}) == []
