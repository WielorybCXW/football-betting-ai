from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(frozen=True)
class AuditDecision:
    publishable: bool
    reasons: tuple[str, ...]


def audit_candidate(*, probability: float, odds: float, ev: float, training_matches: int,
                    data_quality: str, odds_age_hours: float, bookmaker: str,
                    verification_status: str, market_margin_removed: bool = True,
                    min_ev: float = 0.05, max_odds_age_hours: float = 12.0) -> AuditDecision:
    reasons: list[str] = []
    if not 0 < probability < 1:
        reasons.append("niepoprawne prawdopodobieństwo")
    if odds <= 1:
        reasons.append("niepoprawny kurs")
    if training_matches < 150:
        reasons.append("próba treningowa poniżej 150 meczów")
    if data_quality not in {"MODERATE", "HIGH"}:
        reasons.append("niewystarczająca jakość danych")
    if ev < min_ev:
        reasons.append(f"EV poniżej progu {min_ev:.1%}")
    if odds_age_hours < 0 or odds_age_hours > max_odds_age_hours:
        reasons.append("kurs nieaktualny lub z błędnym timestampem")
    if bookmaker.strip().casefold() != "betclic":
        reasons.append("kurs nie pochodzi z Betclic")
    if verification_status != "USER_CONFIRMED":
        reasons.append("kurs Betclic nie został potwierdzony przez użytkownika")
    if not market_margin_removed:
        reasons.append("brak pełnego zestawu kursów do usunięcia marży rynku")
    return AuditDecision(not reasons, tuple(reasons))
