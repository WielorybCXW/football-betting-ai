import csv
import datetime as dt
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db import Base
from app.importers.football_data_csv import import_results_csv
from app.models.schema import Fixture, OddsQuote, PaperBet
from app.engines.prediction_service import scan_upcoming
from app.engines.value_service import find_value_candidates
from app.engines.paper_betting import record_paper_bet, settle_pending


def _write_history(path: Path, count: int = 220):
    teams = ["Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot", "Golf", "Hotel"]
    start = dt.date(2025, 1, 1)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG"])
        for i in range(count):
            home = teams[i % len(teams)]
            away = teams[(i * 3 + 2) % len(teams)]
            if home == away:
                away = teams[(teams.index(home) + 1) % len(teams)]
            writer.writerow([(start + dt.timedelta(days=i)).strftime("%d/%m/%Y"), home, away,
                             (i * 3 + 1) % 4, (i * 5 + 2) % 3])


def test_model_training_requires_explicit_data_rights(tmp_path: Path):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    csv_path = tmp_path / "history.csv"
    _write_history(csv_path)
    future = dt.datetime(2027, 1, 3, 15, 0, tzinfo=dt.timezone.utc)
    with Session(engine) as session:
        import_results_csv(csv_path, session, "TEST", "2025-2026", allow_model_training=False)
        session.add(Fixture(league="TEST", season="2026-2027", kickoff_utc=future,
                           home_team="Alpha", away_team="Bravo", status="SCHEDULED", source="test"))
        session.commit()
        blocked = scan_upcoming(session, now=dt.datetime(2026, 12, 23, tzinfo=dt.timezone.utc),
                                days_ahead=20, min_training_matches=80)
        assert blocked["predictions_created"] == 0

        import_results_csv(csv_path, session, "TEST", "2025-2026", allow_model_training=True)
        ready = scan_upcoming(session, now=dt.datetime(2026, 12, 23, tzinfo=dt.timezone.utc),
                              days_ahead=20, min_training_matches=80)
        assert ready["predictions_created"] == 7
        assert ready["fixtures_skipped"] == 0


def test_value_to_paper_bet_and_settlement(tmp_path: Path):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    csv_path = tmp_path / "history.csv"
    _write_history(csv_path)
    now = dt.datetime.now(dt.timezone.utc)
    future = now + dt.timedelta(days=2)
    with Session(engine) as session:
        import_results_csv(csv_path, session, "TEST", "2025-2026", allow_model_training=True)
        fixture = Fixture(league="TEST", season="2026-2027", kickoff_utc=future,
                          home_team="Alpha", away_team="Bravo", status="SCHEDULED", source="synthetic-test")
        session.add(fixture)
        session.commit()
        stamp = now
        for market, selection in [("1X2", "HOME"), ("1X2", "DRAW"), ("1X2", "AWAY"),
                                  ("BTTS", "YES"), ("BTTS", "NO"),
                                  ("TOTAL_GOALS_2.5", "OVER"), ("TOTAL_GOALS_2.5", "UNDER")]:
            session.add(OddsQuote(fixture_id=fixture.id, market=market, selection=selection,
                                   bookmaker="Betclic", decimal_odds=10.0, source="synthetic-test",
                                   captured_at=stamp, verification_status="USER_CONFIRMED"))
        session.commit()
        scan = scan_upcoming(session, now=now, days_ahead=5, min_training_matches=80)
        assert scan["predictions_created"] == 7
        candidates = [c for c in find_value_candidates(session) if c["audit"].publishable]
        assert candidates
        candidate = candidates[0]
        bet = record_paper_bet(session, candidate["prediction"].id, candidate["quote"].id, 1.0)
        assert bet.status == "PENDING"

        fixture.status = "FINISHED"
        fixture.home_goals = 1
        fixture.away_goals = 0
        session.commit()
        settled = settle_pending(session)
        assert settled["settled"] == 1
        loaded = session.scalar(select(PaperBet).where(PaperBet.id == bet.id))
        assert loaded.status in {"WON", "LOST"}
        assert loaded.pnl_units is not None
