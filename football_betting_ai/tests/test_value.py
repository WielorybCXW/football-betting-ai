import pytest
from app.engines.value import evaluate_value, remove_overround


def test_expected_value_and_fair_odds():
    result = evaluate_value(0.55, 2.0)
    assert result.fair_odds == pytest.approx(1.0 / 0.55)
    assert result.expected_value == pytest.approx(0.10)
    assert result.implied_probability_raw == pytest.approx(0.5)


def test_remove_overround_normalizes_market():
    probs = remove_overround({"HOME": 2.0, "DRAW": 3.5, "AWAY": 4.0})
    assert sum(probs.values()) == pytest.approx(1.0)
    assert probs["HOME"] > probs["AWAY"]


def test_invalid_odds_rejected():
    with pytest.raises(ValueError):
        evaluate_value(0.5, 1.0)
