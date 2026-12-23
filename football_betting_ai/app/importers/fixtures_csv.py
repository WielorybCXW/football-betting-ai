from __future__ import annotations

import csv
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config.settings import get_settings
from app.models.schema import Fixture

REQUIRED = {"league", "kickoff", "home_team", "away_team"}


def _parse_kickoff(value: str) -> datetime:
    dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ZoneInfo(get_settings().timezone))
    return dt.astimezone(timezone.utc)


def import_fixtures_csv(path: str | Path, session: Session, source_default: str = "manual-fixtures-csv") -> dict[str, int]:
    inserted = updated = skipped = 0
    with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or not REQUIRED.issubset(set(reader.fieldnames)):
            raise ValueError(f"Wymagane nagłówki: {', '.join(sorted(REQUIRED))}")
        for row in reader:
            try:
                league = row["league"].strip()
                home = row["home_team"].strip()
                away = row["away_team"].strip()
                kickoff = _parse_kickoff(row["kickoff"])
                if not all((league, home, away)) or home.casefold() == away.casefold():
                    raise ValueError("Niepoprawne drużyny lub liga")
            except Exception:
                skipped += 1
                continue
            external_id = (row.get("external_id") or "").strip() or None
            existing = None
            if external_id:
                existing = session.scalar(select(Fixture).where(Fixture.external_id == external_id))
            if existing is None:
                existing = session.scalar(select(Fixture).where(
                    Fixture.league == league, Fixture.kickoff_utc == kickoff,
                    Fixture.home_team == home, Fixture.away_team == away,
                ))
            if existing:
                existing.kickoff_utc = kickoff
                existing.season = (row.get("season") or "").strip() or existing.season
                existing.status = (row.get("status") or "SCHEDULED").strip().upper()
                existing.source = (row.get("source") or source_default).strip()
                if external_id:
                    existing.external_id = external_id
                updated += 1
            else:
                session.add(Fixture(
                    external_id=external_id,
                    league=league,
                    season=(row.get("season") or "").strip() or None,
                    kickoff_utc=kickoff,
                    home_team=home,
                    away_team=away,
                    status=(row.get("status") or "SCHEDULED").strip().upper(),
                    source=(row.get("source") or source_default).strip(),
                    metadata_json='{"kickoff_time_verified":true}',
                ))
                inserted += 1
    session.commit()
    return {"inserted": inserted, "updated": updated, "skipped": skipped}
