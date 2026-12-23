from __future__ import annotations

from datetime import datetime, timezone
import math
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.schema import Fixture
from app.models.dixon_coles import HistoricalMatch, fit_dixon_coles


def walk_forward_1x2(session: Session, league: str, min_train: int = 150,
                     max_test_matches: int = 300) -> dict:
    rows = session.scalars(select(Fixture).where(
        Fixture.league == league, Fixture.status == "FINISHED",
        Fixture.home_goals.is_not(None), Fixture.away_goals.is_not(None),
    ).order_by(Fixture.kickoff_utc)).all()
    history = []
    for r in rows:
        try:
            rights = json.loads(r.metadata_json or "{}")
        except (TypeError, json.JSONDecodeError):
            rights = {}
        if rights.get("model_training_allowed") is True:
            history.append(HistoricalMatch(
                r.kickoff_utc.replace(tzinfo=timezone.utc) if r.kickoff_utc.tzinfo is None else r.kickoff_utc,
                r.home_team, r.away_team, int(r.home_goals), int(r.away_goals)
            ))
    if len(history) <= min_train:
        return {"status": "BLOCKED", "reason": f"Potrzeba więcej niż {min_train} zakończonych spotkań; jest {len(history)}."}
    test_start = max(min_train, len(history) - max_test_matches)
    brier_total = logloss_total = 0.0
    evaluated = 0
    correct = 0
    for i in range(test_start, len(history)):
        target = history[i]
        train = history[:i]
        try:
            model = fit_dixon_coles(train, as_of=target.date, min_matches=min_train)
            p = model.markets(target.home_team, target.away_team)
        except (ValueError, KeyError, RuntimeError):
            continue
        actual = "HOME" if target.home_goals > target.away_goals else "AWAY" if target.home_goals < target.away_goals else "DRAW"
        probs = [p[("1X2", name)] for name in ("HOME", "DRAW", "AWAY")]
        y = [1.0 if name == actual else 0.0 for name in ("HOME", "DRAW", "AWAY")]
        brier_total += sum((a - b) ** 2 for a, b in zip(probs, y))
        logloss_total -= math.log(max(1e-12, p[("1X2", actual)]))
        correct += int(max(zip(probs, ("HOME", "DRAW", "AWAY")))[1] == actual)
        evaluated += 1
    if not evaluated:
        return {"status": "BLOCKED", "reason": "Nie udało się wykonać żadnej prognozy out-of-sample."}
    return {
        "status": "OK", "league": league, "train_initial": test_start,
        "evaluated": evaluated, "accuracy": correct / evaluated,
        "brier_multiclass": brier_total / evaluated,
        "log_loss": logloss_total / evaluated,
        "roi": None,
        "roi_note": "ROI zablokowane: wymagane są historyczne kursy właściwego bukmachera z timestampem przed meczem.",
        "method": "chronological walk-forward; each forecast uses earlier matches only",
    }
