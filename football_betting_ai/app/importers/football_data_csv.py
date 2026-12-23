from __future__ import annotations

from datetime import datetime, time, timezone
from pathlib import Path

import json
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.schema import Fixture

REQUIRED = {"Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"}


def import_results_csv(path: str | Path, session: Session, league: str, season: str,
                       source: str = "user-provided-csv", allow_model_training: bool = False) -> dict[str, int]:
    """Import a local results CSV matching the football-data.co.uk column format.

    No download is performed. Model fitting is disabled unless the operator
    explicitly asserts that the supplied source license permits it.
    CSV calendar dates are anchored at noon UTC because kick-off time is absent.
    """
    frame = pd.read_csv(path, encoding="latin1")
    missing = REQUIRED - set(frame.columns)
    if missing:
        raise ValueError(f"Brak wymaganych kolumn CSV: {', '.join(sorted(missing))}")
    inserted = updated = skipped = 0
    for row in frame.to_dict(orient="records"):
        if pd.isna(row.get("FTHG")) or pd.isna(row.get("FTAG")):
            skipped += 1
            continue
        date_value = pd.to_datetime(row["Date"], dayfirst=True, errors="coerce")
        if pd.isna(date_value):
            skipped += 1
            continue
        # CSV contains a calendar date, not a verified kick-off time.
        kickoff = datetime.combine(date_value.date(), time(12, 0), tzinfo=timezone.utc)
        home = str(row["HomeTeam"]).strip()
        away = str(row["AwayTeam"]).strip()
        if not home or not away or home.casefold() == "nan" or away.casefold() == "nan":
            skipped += 1
            continue
        existing = session.scalar(select(Fixture).where(
            Fixture.league == league,
            Fixture.kickoff_utc == kickoff,
            Fixture.home_team == home,
            Fixture.away_team == away,
        ))
        if existing:
            existing.home_goals = int(row["FTHG"])
            existing.away_goals = int(row["FTAG"])
            existing.status = "FINISHED"
            existing.season = season
            existing.source = source
            existing.metadata_json = json.dumps({
                "date_precision": "DATE_ONLY", "kickoff_time_verified": False,
                "model_training_allowed": bool(allow_model_training),
                "model_training_permission_asserted_by_operator": bool(allow_model_training),
            })
            updated += 1
        else:
            session.add(Fixture(
                league=league, season=season, kickoff_utc=kickoff,
                home_team=home, away_team=away,
                home_goals=int(row["FTHG"]), away_goals=int(row["FTAG"]),
                status="FINISHED", source=source,
                metadata_json=json.dumps({
                    "date_precision": "DATE_ONLY", "kickoff_time_verified": False,
                    "model_training_allowed": bool(allow_model_training),
                    "model_training_permission_asserted_by_operator": bool(allow_model_training),
                }),
            ))
            inserted += 1
    session.commit()
    return {"inserted": inserted, "updated": updated, "skipped": skipped}
