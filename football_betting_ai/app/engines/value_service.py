from __future__ import annotations

from datetime import datetime, timezone
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config.settings import get_settings
from app.engines.audit import audit_candidate
from app.engines.value import evaluate_value, remove_overround
from app.models.schema import Fixture, OddsQuote, Prediction


def find_value_candidates(session: Session) -> list[dict]:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    predictions = session.scalars(select(Prediction).order_by(Prediction.created_at.desc())).all()
    quotes = session.scalars(select(OddsQuote).order_by(OddsQuote.captured_at.desc())).all()
    latest_quote: dict[tuple[int, str, str, str], OddsQuote] = {}
    for q in quotes:
        key = (q.fixture_id, q.market, q.selection, q.bookmaker.casefold())
        if key not in latest_quote:
            latest_quote[key] = q
    by_market: dict[tuple[int, str, str], list[OddsQuote]] = defaultdict(list)
    for q in latest_quote.values():
        by_market[(q.fixture_id, q.market, q.bookmaker.casefold())].append(q)

    latest_prediction: dict[tuple[int, str, str], Prediction] = {}
    for p in predictions:
        latest_prediction.setdefault((p.fixture_id, p.market, p.selection), p)

    candidates: list[dict] = []
    for key, p in latest_prediction.items():
        fixture_id, market, selection = key
        q = latest_quote.get((fixture_id, market, selection, "betclic"))
        if q is None:
            continue
        fixture = session.get(Fixture, fixture_id)
        if fixture is None or fixture.status != "SCHEDULED":
            continue
        kickoff = fixture.kickoff_utc.replace(tzinfo=timezone.utc) if fixture.kickoff_utc.tzinfo is None else fixture.kickoff_utc.astimezone(timezone.utc)
        if kickoff <= now:
            continue
        captured = q.captured_at.replace(tzinfo=timezone.utc) if q.captured_at.tzinfo is None else q.captured_at.astimezone(timezone.utc)
        age_hours = (now - captured).total_seconds() / 3600.0
        siblings = {x.selection: x.decimal_odds for x in by_market[(fixture_id, market, "betclic")]}
        required = {"HOME", "DRAW", "AWAY"} if market == "1X2" else {"YES", "NO"} if market == "BTTS" else {"OVER", "UNDER"} if market == "TOTAL_GOALS_2.5" else set()
        no_vig = None
        market_margin_removed = bool(required) and required.issubset(siblings)
        if market_margin_removed:
            try:
                no_vig = remove_overround({k: siblings[k] for k in required})[selection]
            except (ValueError, KeyError):
                no_vig = None
                market_margin_removed = False
        val = evaluate_value(p.probability, q.decimal_odds, no_vig)
        audit = audit_candidate(
            probability=p.probability, odds=q.decimal_odds, ev=val.expected_value,
            training_matches=p.training_matches, data_quality=p.data_quality,
            odds_age_hours=age_hours, bookmaker=q.bookmaker,
            verification_status=q.verification_status, market_margin_removed=market_margin_removed,
            min_ev=settings.min_value_ev, max_odds_age_hours=settings.max_odds_age_hours,
        )
        candidates.append({
            "fixture": fixture, "prediction": p, "quote": q, "value": val,
            "audit": audit, "odds_age_hours": age_hours,
        })
    candidates.sort(key=lambda c: (c["audit"].publishable, c["value"].expected_value), reverse=True)
    return candidates
