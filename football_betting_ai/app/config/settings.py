from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    telegram_bot_token: str | None
    telegram_owner_id: int | None
    api_football_key: str | None
    database_url: str
    timezone: str
    api_football_daily_budget: int
    min_value_ev: float
    max_odds_age_hours: int


def _optional_int(value: str | None) -> int | None:
    if not value:
        return None
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError("TELEGRAM_OWNER_ID musi być liczbą całkowitą.") from exc


def get_settings() -> Settings:
    return Settings(
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN") or None,
        telegram_owner_id=_optional_int(os.getenv("TELEGRAM_OWNER_ID")),
        api_football_key=os.getenv("API_FOOTBALL_KEY") or None,
        database_url=os.getenv("DATABASE_URL", "sqlite:///./data/football_betting_ai.db"),
        timezone=os.getenv("TIMEZONE", "Europe/Warsaw"),
        api_football_daily_budget=int(os.getenv("API_FOOTBALL_DAILY_BUDGET", "80")),
        min_value_ev=float(os.getenv("MIN_VALUE_EV", "0.05")),
        max_odds_age_hours=int(os.getenv("MAX_ODDS_AGE_HOURS", "12")),
    )
