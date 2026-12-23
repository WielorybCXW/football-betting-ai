from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.schema import Fixture, Prediction
from app.models.dixon_coles import HistoricalMatch, fit_dixon_coles


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def scan_upcoming(session: Session, *, now: datetime | None = None, days_ahead: int = 7,
                  min_training_matches: int = 80) -> dict[str, int]:
    now = _as_utc(now or datetime.now(timezone.utc))
    end = now.timestamp() + days_ahead * 86400
    fixtures = session.scalars(select(Fixture).where(
        Fixture.status == "SCHEDULED",
        Fixture.kickoff_utc >= now,
    ).order_by(Fixture.kickoff_utc)).all()
    fixtures = [f for f in fixtures if _as_utc(f.kickoff_utc).timestamp() <= end]
    made = skipped = 0
    for fixture in fixtures:
        kickoff = _as_utc(fixture.kickoff_utc)
        hist_rows = session.scalars(select(Fixture).where(
            Fixture.league == fixture.league,
            Fixture.status == "FINISHED",
            Fixture.home_goals.is_not(None),
            Fixture.away_goals.is_not(None),
            Fixture.kickoff_utc < kickoff,
        ).order_by(Fixture.kickoff_utc)).all()
        history = []
        for r in hist_rows:
            try:
                rights = json.loads(r.metadata_json or "{}")
            except (TypeError, json.JSONDecodeError):
                rights = {}
            if rights.get("model_training_allowed") is True:
                history.append(HistoricalMatch(_as_utc(r.kickoff_utc), r.home_team, r.away_team,
                                               int(r.home_goals), int(r.away_goals)))
        if len(history) < min_training_matches:
            skipped += 1
            continue
        appearances: dict[str, int] = {}
        for match in history:
            appearances[match.home_team] = appearances.get(match.home_team, 0) + 1
            appearances[match.away_team] = appearances.get(match.away_team, 0) + 1
        if appearances.get(fixture.home_team, 0) < 5 or appearances.get(fixture.away_team, 0) < 5:
            skipped += 1
            continue
        try:
            model = fit_dixon_coles(history, as_of=kickoff, min_matches=min_training_matches)
            market_probs = model.markets(fixture.home_team, fixture.away_team)
            lam_h, lam_a = model.expected_goals(fixture.home_team, fixture.away_team)
        except (ValueError, KeyError, RuntimeError, ArithmeticError):
            skipped += 1
            continue
        quality = "HIGH" if model.training_matches >= 500 else "MODERATE" if model.training_matches >= 200 else "LOW"
        rationale = (f"Dixon-Coles/Poisson; {model.training_matches} meczów historycznych; "
                     f"lambda_home={lam_h:.2f}, lambda_away={lam_a:.2f}. "
                     "Brak automatycznego uwzględnienia kontuzji, składów i informacji taktycznych.")
        for (market, selection), probability in market_probs.items():
            if not 0 < probability < 1:
                continue
            snapshot = {
                "training_matches": model.training_matches,
                "trained_until": model.trained_until.isoformat(),
                "baseline_log_rate": model.baseline_log_rate,
                "home_advantage": model.home_advantage,
                "rho": model.rho,
                "lambda_home": lam_h,
                "lambda_away": lam_a,
                "probability": probability,
                "model_version": model.version,
                "feature_scope": "scoreline-only; no lineups, injury or odds features",
            }
            session.add(Prediction(
                fixture_id=fixture.id,
                market=market,
                selection=selection,
                probability=float(probability),
                fair_odds=1.0 / float(probability),
                model_version=model.version,
                training_matches=model.training_matches,
                data_quality=quality,
                created_at=now,
                rationale=rationale,
                snapshot_json=json.dumps(snapshot, ensure_ascii=False),
            ))
            made += 1
    session.commit()
    return {"fixtures_found": len(fixtures), "predictions_created": made, "fixtures_skipped": skipped}
