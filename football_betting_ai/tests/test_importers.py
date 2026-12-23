from pathlib import Path
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db import Base
from app.models.schema import Fixture
from app.importers.football_data_csv import import_results_csv


def test_import_results_csv(tmp_path: Path):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    file = tmp_path / "sample.csv"
    file.write_text(
        "Date,HomeTeam,AwayTeam,FTHG,FTAG\n01/08/2025,Alpha,Beta,2,1\n02/08/2025,Gamma,Delta,0,0\n03/08/2025,Alpha,Gamma,,\n",
        encoding="utf-8",
    )
    with Session(engine) as session:
        result = import_results_csv(file, session, "TEST", "2025-2026")
        rows = session.scalars(select(Fixture)).all()
        assert result == {"inserted": 2, "updated": 0, "skipped": 1}
        assert len(rows) == 2
        assert rows[0].status == "FINISHED"
        assert '"model_training_allowed": false' in rows[0].metadata_json


def test_paper_bet_snapshot_is_immutable():
    import pytest
    from sqlalchemy.exc import DBAPIError
    from datetime import datetime, timezone
    from app.models.schema import PaperBet
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        bet = PaperBet(prediction_id=1, odds_quote_id=1, bookmaker="Betclic", odds_at_pick=2.0,
                       stake_units=1.0, status="PENDING", immutable_snapshot="{}")
        session.add(bet)
        session.commit()
        bet.status = "WON"
        session.commit()
        bet.odds_at_pick = 3.0
        with pytest.raises(DBAPIError):
            session.commit()
        session.rollback()
