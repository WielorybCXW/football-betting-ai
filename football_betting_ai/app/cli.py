from __future__ import annotations

import argparse
import asyncio
import json
from datetime import datetime, timezone

from sqlalchemy import select

from app.db import SessionLocal, init_db
from app.importers.football_data_csv import import_results_csv
from app.importers.fixtures_csv import import_fixtures_csv
from app.importers.odds_csv import import_odds_csv
from app.engines.prediction_service import scan_upcoming
from app.engines.paper_betting import settle_pending, paper_stats
from app.engines.backtesting import walk_forward_1x2


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="fbai", description="Football Betting AI — lokalny system analityczny")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init-db", help="Utwórz lokalną bazę SQLite")

    p = sub.add_parser("import-results", help="Importuj ręcznie pobrany CSV z wynikami historycznymi")
    p.add_argument("file")
    p.add_argument("--league", required=True, help="Kod ligi, np. PL")
    p.add_argument("--season", required=True, help="Sezon, np. 2025-2026")
    p.add_argument("--source", default="user-provided-csv", help="Nazwa źródła danych")
    p.add_argument("--allow-model-training", action="store_true", help="Potwierdź, że licencja źródła pozwala na trening modelu")

    p = sub.add_parser("import-fixtures", help="Importuj lokalny CSV z terminarzem")
    p.add_argument("file")

    p = sub.add_parser("import-odds", help="Importuj kursy z lokalnego CSV; nie pobiera kursów z Betclic")
    p.add_argument("file")

    p = sub.add_parser("sync-api-football", help="Pobierz terminarze przez API-Football (opcjonalny klucz)")
    p.add_argument("--from", dest="date_from", required=True, help="YYYY-MM-DD")
    p.add_argument("--to", dest="date_to", required=True, help="YYYY-MM-DD")
    p.add_argument("--season", type=int, default=2026)
    p.add_argument("--leagues", default="", help="Klucze oddzielone przecinkiem, np. PL,LALIGA,UCL; puste = wszystkie skonfigurowane")

    p = sub.add_parser("scan", help="Policz prognozy pre-match na podstawie zapisanej historii")
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--min-training", type=int, default=80)

    sub.add_parser("settle", help="Rozlicz paper bets dla meczów oznaczonych FINISHED")
    sub.add_parser("stats", help="Pokaż statystyki paper bettingu")

    p = sub.add_parser("backtest", help="Chronologiczny walk-forward 1X2; nie liczy ROI bez historycznych kursów")
    p.add_argument("--league", required=True)
    p.add_argument("--min-train", type=int, default=150)
    p.add_argument("--max-test", type=int, default=300)

    sub.add_parser("bot", help="Uruchom prywatnego bota Telegram")
    return parser


def main() -> None:
    args = _parser().parse_args()
    if args.command == "bot":
        from app.bot.main import main as bot_main
        asyncio.run(bot_main())
        return

    init_db()
    if args.command == "init-db":
        print("OK: baza danych utworzona.")
        return

    with SessionLocal() as session:
        if args.command == "import-results":
            result = import_results_csv(args.file, session, args.league, args.season,
                                        source=args.source, allow_model_training=args.allow_model_training)
        elif args.command == "import-fixtures":
            result = import_fixtures_csv(args.file, session)
        elif args.command == "import-odds":
            result = import_odds_csv(args.file, session)
        elif args.command == "sync-api-football":
            from app.data_sources.api_football import sync_fixtures
            keys = [x.strip().upper() for x in args.leagues.split(",") if x.strip()] or None
            result = sync_fixtures(session, args.date_from, args.date_to, args.season, keys)
        elif args.command == "scan":
            result = scan_upcoming(session, days_ahead=max(1, args.days), min_training_matches=max(30, args.min_training))
        elif args.command == "settle":
            result = settle_pending(session)
        elif args.command == "stats":
            result = paper_stats(session)
        elif args.command == "backtest":
            result = walk_forward_1x2(session, args.league, args.min_train, args.max_test)
        else:
            raise SystemExit("Nieobsługiwana komenda.")
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
