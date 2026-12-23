from __future__ import annotations

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class ValueResult:
    probability: float
    decimal_odds: float
    fair_odds: float
    implied_probability_raw: float
    expected_value: float
    edge_vs_raw_market: float


def evaluate_value(probability: float, decimal_odds: float, market_probability_no_vig: float | None = None) -> ValueResult:
    if not (0.0 < probability < 1.0):
        raise ValueError("Prawdopodobieństwo musi być z przedziału (0, 1).")
    if not (decimal_odds > 1.0 and isfinite(decimal_odds)):
        raise ValueError("Kurs dziesiętny musi być większy od 1.00.")
    implied = 1.0 / decimal_odds
    fair = 1.0 / probability
    ev = probability * decimal_odds - 1.0
    market_p = market_probability_no_vig if market_probability_no_vig is not None else implied
    if not 0 <= market_p <= 1:
        raise ValueError("Prawdopodobieństwo rynku po usunięciu marży musi być w [0, 1].")
    return ValueResult(probability, decimal_odds, fair, implied, ev, probability - market_p)


def remove_overround(odds: dict[str, float]) -> dict[str, float]:
    """Proportional no-vig normalization for a complete mutually-exclusive market."""
    if len(odds) < 2 or any(o <= 1 or not isfinite(o) for o in odds.values()):
        raise ValueError("Do usunięcia marży potrzebne są co najmniej dwa poprawne kursy.")
    implied = {selection: 1.0 / price for selection, price in odds.items()}
    total = sum(implied.values())
    if total <= 0:
        raise ValueError("Niepoprawna suma prawdopodobieństw implikowanych.")
    return {selection: value / total for selection, value in implied.items()}
