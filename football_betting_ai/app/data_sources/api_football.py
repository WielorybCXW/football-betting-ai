from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config.settings import get_settings
from app.models.schema import ApiCache, ApiUsage, Fixture

BASE_URL = "https://v3.football.api-sports.io"

# API-Football identifiers. Coverage/season availability must still be checked
# in the provider response for each competition and season.
COMPETITIONS = {
    "PL": (39, "Premier League"),
    "LALIGA": (140, "La Liga"),
    "SERIE_A": (135, "Serie A"),
    "BUNDESLIGA": (78, "Bundesliga"),
    "LIGUE_1": (61, "Ligue 1"),
    "PRIMEIRA": (94, "Primeira Liga"),
    "EREDIVISIE": (88, "Eredivisie"),
    "BELGIUM": (144, "Belgian Pro League"),
    "SUPER_LIG": (203, "Süper Lig"),
    "EKSTRAKLASA": (106, "Ekstraklasa"),
    "UCL": (2, "Liga Mistrzów"),
    "UEL": (3, "Liga Europy"),
    "UECL": (848, "Liga Konferencji"),
}


class ApiFootballError(RuntimeError):
    pass


class ApiFootballClient:
    def __init__(self, session: Session):
        settings = get_settings()
        if not settings.api_football_key:
            raise ApiFootballError("Brak API_FOOTBALL_KEY w lokalnym pliku .env.")
        self.key = settings.api_football_key
        self.session = session
        self.daily_budget = settings.api_football_daily_budget

    def get(self, endpoint: str, params: dict[str, str], cache_minutes: int = 360) -> dict:
        cache_key = sha256((endpoint + "?" + urlencode(sorted(params.items()))).encode()).hexdigest()
        now = datetime.now(timezone.utc)
        cached = self.session.get(ApiCache, cache_key)
        if cached and cached.expires_at.replace(tzinfo=timezone.utc) > now:
            return json.loads(cached.payload_json)

        today = now.date().isoformat()
        used = self.session.scalar(select(func.count(ApiUsage.id)).where(ApiUsage.utc_day == today)) or 0
        if used >= self.daily_budget:
            raise ApiFootballError(f"Osiągnięto lokalny limit bezpieczeństwa: {used}/{self.daily_budget} zapytań API dzisiaj.")

        url = f"{BASE_URL}/{endpoint.lstrip('/')}?{urlencode(params)}"
        request = Request(url, headers={"x-apisports-key": self.key, "User-Agent": "FootballBettingAI/0.1"})
        try:
            with urlopen(request, timeout=20) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except Exception as exc:
            # Count every attempted external request, including timeouts.
            self.session.add(ApiUsage(utc_day=today, endpoint=endpoint, called_at=now))
            self.session.commit()
            raise ApiFootballError(f"Błąd połączenia z API-Football: {type(exc).__name__}: {exc}") from exc
        self.session.add(ApiUsage(utc_day=today, endpoint=endpoint, called_at=now))
        errors = payload.get("errors")
        if errors:
            self.session.commit()
            raise ApiFootballError(f"API-Football zwróciło błąd: {errors}")
        if cached:
            cached.payload_json = json.dumps(payload, ensure_ascii=False)
            cached.fetched_at = now
            cached.expires_at = now + timedelta(minutes=cache_minutes)
        else:
            self.session.add(ApiCache(cache_key=cache_key, payload_json=json.dumps(payload, ensure_ascii=False),
                                      fetched_at=now, expires_at=now + timedelta(minutes=cache_minutes)))
        self.session.commit()
        return payload


def sync_fixtures(session: Session, date_from: str, date_to: str, season: int = 2026,
                  competition_keys: list[str] | None = None) -> dict[str, int]:
    client = ApiFootballClient(session)
    keys = competition_keys or list(COMPETITIONS)
    inserted = updated = unavailable = 0
    for key in keys:
        if key not in COMPETITIONS:
            unavailable += 1
            continue
        league_id, league_name = COMPETITIONS[key]
        try:
            payload = client.get("fixtures", {
                "league": str(league_id), "season": str(season),
                "from": date_from, "to": date_to, "timezone": "UTC",
            })
        except ApiFootballError:
            unavailable += 1
            continue
        for item in payload.get("response", []):
            try:
                fx = item["fixture"]
                teams = item["teams"]
                kickoff = datetime.fromisoformat(fx["date"].replace("Z", "+00:00")).astimezone(timezone.utc)
                ext_id = f"API-FOOTBALL-{fx['id']}"
                row = session.scalar(select(Fixture).where(Fixture.external_id == ext_id))
                status_code = item.get("fixture", {}).get("status", {}).get("short", "NS")
                status = "FINISHED" if status_code in {"FT", "AET", "PEN"} else "SCHEDULED"
                goals = item.get("goals", {})
                home_goals, away_goals = goals.get("home"), goals.get("away")
                if status != "FINISHED":
                    home_goals = away_goals = None
                if row is None:
                    row = Fixture(
                        external_id=ext_id, league=league_name, season=str(season), kickoff_utc=kickoff,
                        home_team=teams["home"]["name"], away_team=teams["away"]["name"],
                        home_goals=home_goals, away_goals=away_goals, status=status,
                        source="API-Football", metadata_json=json.dumps({"provider_fixture_id": fx["id"],
                            "league_id": league_id, "status_code": status_code}, ensure_ascii=False),
                    )
                    session.add(row)
                    inserted += 1
                else:
                    row.kickoff_utc = kickoff
                    row.home_goals, row.away_goals, row.status = home_goals, away_goals, status
                    row.source = "API-Football"
                    updated += 1
            except (KeyError, TypeError, ValueError):
                unavailable += 1
        session.commit()
    return {"inserted": inserted, "updated": updated, "competition_calls_unavailable": unavailable}
