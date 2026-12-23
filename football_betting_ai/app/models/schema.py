from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import DateTime, DDL, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, event
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Fixture(Base):
    __tablename__ = "fixtures"
    __table_args__ = (
        UniqueConstraint("league", "kickoff_utc", "home_team", "away_team", name="uq_fixture_natural"),
        Index("ix_fixture_kickoff", "kickoff_utc"),
        Index("ix_fixture_league_status", "league", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    external_id: Mapped[str | None] = mapped_column(String(120), unique=True, nullable=True)
    league: Mapped[str] = mapped_column(String(80), nullable=False)
    season: Mapped[str | None] = mapped_column(String(20), nullable=True)
    kickoff_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    home_team: Mapped[str] = mapped_column(String(160), nullable=False)
    away_team: Mapped[str] = mapped_column(String(160), nullable=False)
    home_goals: Mapped[int | None] = mapped_column(Integer, nullable=True)
    away_goals: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="SCHEDULED", nullable=False)
    source: Mapped[str] = mapped_column(String(120), nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    metadata_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    odds: Mapped[list["OddsQuote"]] = relationship(back_populates="fixture", cascade="all, delete-orphan")
    predictions: Mapped[list["Prediction"]] = relationship(back_populates="fixture", cascade="all, delete-orphan")


class OddsQuote(Base):
    __tablename__ = "odds_quotes"
    __table_args__ = (
        Index("ix_odds_fixture_market_time", "fixture_id", "market", "selection", "captured_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    fixture_id: Mapped[int] = mapped_column(ForeignKey("fixtures.id", ondelete="CASCADE"), nullable=False)
    market: Mapped[str] = mapped_column(String(50), nullable=False)
    selection: Mapped[str] = mapped_column(String(50), nullable=False)
    bookmaker: Mapped[str] = mapped_column(String(80), nullable=False)
    decimal_odds: Mapped[float] = mapped_column(Float, nullable=False)
    source: Mapped[str] = mapped_column(String(120), nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    verification_status: Mapped[str] = mapped_column(String(30), default="UNVERIFIED", nullable=False)
    raw_payload: Mapped[str | None] = mapped_column(Text, nullable=True)

    fixture: Mapped[Fixture] = relationship(back_populates="odds")


class Prediction(Base):
    __tablename__ = "predictions"
    __table_args__ = (
        Index("ix_prediction_fixture_created", "fixture_id", "created_at"),
        Index("ix_prediction_market", "market", "selection"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    fixture_id: Mapped[int] = mapped_column(ForeignKey("fixtures.id", ondelete="CASCADE"), nullable=False)
    market: Mapped[str] = mapped_column(String(50), nullable=False)
    selection: Mapped[str] = mapped_column(String(50), nullable=False)
    probability: Mapped[float] = mapped_column(Float, nullable=False)
    fair_odds: Mapped[float] = mapped_column(Float, nullable=False)
    model_version: Mapped[str] = mapped_column(String(50), nullable=False)
    training_matches: Mapped[int] = mapped_column(Integer, nullable=False)
    data_quality: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    snapshot_json: Mapped[str] = mapped_column(Text, nullable=False)

    fixture: Mapped[Fixture] = relationship(back_populates="predictions")


class PaperBet(Base):
    __tablename__ = "paper_bets"
    __table_args__ = (Index("ix_paper_status", "status"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    prediction_id: Mapped[int] = mapped_column(ForeignKey("predictions.id"), nullable=False)
    odds_quote_id: Mapped[int] = mapped_column(ForeignKey("odds_quotes.id"), nullable=False)
    bookmaker: Mapped[str] = mapped_column(String(80), nullable=False)
    odds_at_pick: Mapped[float] = mapped_column(Float, nullable=False)
    stake_units: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="PENDING", nullable=False)
    pnl_units: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    immutable_snapshot: Mapped[str] = mapped_column(Text, nullable=False)


class ApiCache(Base):
    __tablename__ = "api_cache"
    cache_key: Mapped[str] = mapped_column(String(255), primary_key=True)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ApiUsage(Base):
    __tablename__ = "api_usage"
    __table_args__ = (Index("ix_api_usage_day", "utc_day"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    utc_day: Mapped[str] = mapped_column(String(10), nullable=False)
    endpoint: Mapped[str] = mapped_column(String(100), nullable=False)
    called_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


# Paper-bet decision fields are append-only. Settlement may update only status/P&L columns.
event.listen(
    PaperBet.__table__,
    "after_create",
    DDL("""CREATE TRIGGER IF NOT EXISTS trg_paper_bets_snapshot_immutable
    BEFORE UPDATE OF prediction_id, odds_quote_id, bookmaker, odds_at_pick, stake_units, created_at, immutable_snapshot
    ON paper_bets BEGIN SELECT RAISE(ABORT, 'paper bet decision snapshot is immutable'); END;""").execute_if(dialect="sqlite"),
)
event.listen(
    PaperBet.__table__,
    "after_create",
    DDL("""CREATE TRIGGER IF NOT EXISTS trg_paper_bets_no_delete
    BEFORE DELETE ON paper_bets BEGIN SELECT RAISE(ABORT, 'paper bets are append-only'); END;""").execute_if(dialect="sqlite"),
)
