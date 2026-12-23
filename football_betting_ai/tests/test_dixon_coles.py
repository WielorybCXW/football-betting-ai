from datetime import datetime, timedelta, timezone

import pytest
from app.models.dixon_coles import HistoricalMatch, fit_dixon_coles


def _history(n=72):
    base = datetime(2025, 1, 1, tzinfo=timezone.utc)
    teams = ["A", "B", "C", "D", "E", "F"]
    rows = []
    for i in range(n):
        home = teams[i % len(teams)]
        away = teams[(i + 1 + (i // 6)) % len(teams)]
        if home == away:
            away = teams[(i + 2) % len(teams)]
        # Deterministic, plausible score pattern for repeatable test data.
        hg = (i * 3 + 1) % 4
        ag = (i * 5 + 2) % 3
        rows.append(HistoricalMatch(base + timedelta(days=i), home, away, hg, ag))
    return rows


def test_dc_fit_and_probabilities_sum_to_one():
    rows = _history()
    as_of = rows[-1].date + timedelta(days=1)
    model = fit_dixon_coles(rows, as_of=as_of, min_matches=30)
    matrix = model.score_matrix("A", "B")
    markets = model.markets("A", "B")
    assert matrix.sum() == pytest.approx(1.0)
    assert sum(markets[("1X2", x)] for x in ("HOME", "DRAW", "AWAY")) == pytest.approx(1.0)
    assert 0 < markets[("BTTS", "YES")] < 1
    assert model.training_matches == len(rows)


def test_future_matches_are_not_used():
    rows = _history(60)
    cutoff = rows[40].date
    model = fit_dixon_coles(rows, as_of=cutoff, min_matches=30)
    assert model.training_matches == 40


def test_not_enough_history_fails_closed():
    with pytest.raises(ValueError):
        fit_dixon_coles(_history(20), min_matches=30)
