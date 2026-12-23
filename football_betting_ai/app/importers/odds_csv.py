from __future__ import annotations

import csv
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.importers.fixtures_csv import _parse_kickoff
from app.models.schema import Fixture, OddsQuote

REQUIRED = {"league", "kickoff", "home_team", "away_team", "market", "selection", "bookmaker", "odds", "captured_at"}


def import_odds_csv(path: str | Path, session: Session, source_default: str = "manual-user-import") -> dict[str, int]:
    inserted = skipped = unmatched = 0
    with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or not REQUIRED.issubset(set(reader.fieldnames)):
            raise ValueError(f"Wymagane nagłówki: {', '.join(sorted(REQUIRED))}")
        for row in reader:
            try:
                league = row["league"].strip()
                kickoff = _parse_kickoff(row["kickoff"])
                home, away = row["home_team"].strip(), row["away_team"].strip()
                odds = float(row["odds"].replace(",", "."))
                captured = datetime.fromisoformat(row["captured_at"].strip().replace("Z", "+00:00"))
                if captured.tzinfo is None:
                    raise ValueError("captured_at musi zawierać strefę czasową")
                captured = captured.astimezone(timezone.utc)
                if odds <= 1:
                    raise ValueError("Kurs musi być > 1.00")
            except Exception:
                skipped += 1
                continue
            fixture = session.scalar(select(Fixture).where(
                Fixture.league == league,
                Fixture.kickoff_utc == kickoff,
                Fixture.home_team == home,
                Fixture.away_team == away,
            ))
            if fixture is None:
                unmatched += 1
                continue
            bookmaker = row["bookmaker"].strip()
            status = (row.get("verification_status") or "UNVERIFIED").strip().upper()
            if status not in {"UNVERIFIED", "USER_CONFIRMED"}:
                status = "UNVERIFIED"
            session.add(OddsQuote(
                fixture_id=fixture.id,
                market=row["market"].strip().upper(),
                selection=row["selection"].strip().upper(),
                bookmaker=bookmaker,
                decimal_odds=odds,
                source=(row.get("source") or source_default).strip(),
                captured_at=captured,
                verification_status=status,
            ))
            inserted += 1
    session.commit()
    return {"inserted": inserted, "unmatched": unmatched, "skipped": skipped}
