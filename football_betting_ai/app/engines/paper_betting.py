from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.schema import Fixture, OddsQuote, PaperBet, Prediction


def record_paper_bet(session: Session, prediction_id: int, odds_quote_id: int, stake_units: float = 1.0) -> PaperBet:
    if stake_units <= 0 or stake_units > 2:
        raise ValueError("Stawka paper betting musi być >0 i nie większa niż 2 jednostki.")
    prediction = session.get(Prediction, prediction_id)
    quote = session.get(OddsQuote, odds_quote_id)
    if prediction is None or quote is None or prediction.fixture_id != quote.fixture_id:
        raise ValueError("Prognoza i kurs nie istnieją albo dotyczą różnych meczów.")
    from app.engines.value_service import find_value_candidates
    eligible = any(c["prediction"].id == prediction_id and c["quote"].id == odds_quote_id and c["audit"].publishable
                   for c in find_value_candidates(session))
    if not eligible:
        raise ValueError("Typ nie przeszedł audytu value. Wymagany jest aktualny, potwierdzony kurs Betclic, usunięta marża rynku, odpowiednia próba i jakość danych.")
    snapshot = {
        "prediction_id": prediction.id,
        "fixture_id": prediction.fixture_id,
        "market": prediction.market,
        "selection": prediction.selection,
        "probability": prediction.probability,
        "fair_odds": prediction.fair_odds,
        "model_version": prediction.model_version,
        "quote_id": quote.id,
        "bookmaker": quote.bookmaker,
        "odds": quote.decimal_odds,
        "source": quote.source,
        "captured_at": quote.captured_at.isoformat(),
        "verification_status": quote.verification_status,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    bet = PaperBet(
        prediction_id=prediction.id,
        odds_quote_id=quote.id,
        bookmaker=quote.bookmaker,
        odds_at_pick=quote.decimal_odds,
        stake_units=stake_units,
        status="PENDING",
        immutable_snapshot=json.dumps(snapshot, ensure_ascii=False),
    )
    session.add(bet)
    session.commit()
    session.refresh(bet)
    return bet


def _is_winner(fixture: Fixture, prediction: Prediction) -> bool | None:
    if fixture.home_goals is None or fixture.away_goals is None:
        return None
    hg, ag = fixture.home_goals, fixture.away_goals
    if prediction.market == "1X2":
        outcome = "HOME" if hg > ag else "AWAY" if ag > hg else "DRAW"
        return prediction.selection == outcome
    if prediction.market == "BTTS":
        yes = hg > 0 and ag > 0
        return prediction.selection == ("YES" if yes else "NO")
    if prediction.market == "TOTAL_GOALS_2.5":
        over = hg + ag >= 3
        return prediction.selection == ("OVER" if over else "UNDER")
    return None


def settle_pending(session: Session) -> dict[str, int]:
    bets = session.scalars(select(PaperBet).where(PaperBet.status == "PENDING")).all()
    settled = skipped = 0
    for bet in bets:
        prediction = session.get(Prediction, bet.prediction_id)
        fixture = session.get(Fixture, prediction.fixture_id) if prediction else None
        if prediction is None or fixture is None or fixture.status != "FINISHED":
            continue
        won = _is_winner(fixture, prediction)
        if won is None:
            skipped += 1
            continue
        bet.status = "WON" if won else "LOST"
        bet.pnl_units = bet.stake_units * (bet.odds_at_pick - 1.0) if won else -bet.stake_units
        bet.settled_at = datetime.now(timezone.utc)
        settled += 1
    session.commit()
    return {"settled": settled, "still_pending": len(bets) - settled, "skipped": skipped}


def paper_stats(session: Session) -> dict[str, float | int]:
    bets = session.scalars(select(PaperBet)).all()
    settled = [b for b in bets if b.status in {"WON", "LOST", "VOID"}]
    wins = sum(1 for b in settled if b.status == "WON")
    staked = sum(b.stake_units for b in settled if b.status in {"WON", "LOST"})
    profit = sum((b.pnl_units or 0.0) for b in settled)
    return {
        "total": len(bets), "settled": len(settled), "wins": wins,
        "win_rate": wins / len([b for b in settled if b.status in {"WON", "LOST"}]) if any(b.status in {"WON", "LOST"} for b in settled) else 0.0,
        "staked_units": staked, "profit_units": profit,
        "roi": profit / staked if staked else 0.0,
    }
