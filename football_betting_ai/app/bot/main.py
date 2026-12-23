from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand

from app.config.settings import get_settings
from app.db import init_db
from app.bot.handlers import router
from app.engines.paper_betting import settle_pending
from app.engines.prediction_service import scan_upcoming


def _scheduled_refresh() -> dict:
    from app.data_sources.api_football import sync_fixtures
    from app.db import SessionLocal
    local_now = datetime.now(ZoneInfo("Europe/Warsaw"))
    season = local_now.year if local_now.month >= 7 else local_now.year - 1
    date_from = (local_now.date() - timedelta(days=3)).isoformat()
    date_to = (local_now.date() + timedelta(days=8)).isoformat()
    with SessionLocal() as session:
        synced = sync_fixtures(session, date_from, date_to, season)
        scanned = scan_upcoming(session, days_ahead=7, min_training_matches=80)
        settled = settle_pending(session)
    return {"sync": synced, "scan": scanned, "settle": settled}


async def _scheduler_loop() -> None:
    settings = get_settings()
    while True:
        if settings.api_football_key:
            try:
                result = await asyncio.to_thread(_scheduled_refresh)
                logging.getLogger(__name__).info("Scheduled refresh completed: %s", result)
            except Exception:
                logging.getLogger(__name__).exception("Scheduled refresh failed")
        await asyncio.sleep(6 * 60 * 60)


async def main() -> None:
    settings = get_settings()
    if not settings.telegram_bot_token:
        raise SystemExit("Brak TELEGRAM_BOT_TOKEN. Ustaw NOWY token lokalnie w .env po cofnięciu ujawnionego tokena w BotFather.")
    init_db()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    bot = Bot(settings.telegram_bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.include_router(router)
    scheduler_task = asyncio.create_task(_scheduler_loop())
    try:
        await bot.set_my_commands([
            BotCommand(command="start", description="Menu główne"),
            BotCommand(command="today", description="Dzisiejsze mecze"),
            BotCommand(command="tomorrow", description="Jutrzejsze mecze"),
            BotCommand(command="fixtures", description="Najbliższe mecze"),
            BotCommand(command="team", description="Profil wynikowy drużyny"),
            BotCommand(command="value", description="Kandydaci value"),
            BotCommand(command="singles", description="Pojedyncze kandydatury value"),
            BotCommand(command="btts", description="Rynek BTTS"),
            BotCommand(command="corners", description="Status rynku rożnych"),
            BotCommand(command="cards", description="Status rynku kartek"),
            BotCommand(command="coupons", description="Status kuponów AKO"),
            BotCommand(command="live", description="Status danych live"),
            BotCommand(command="analysis", description="Analiza meczu: /analysis ID"),
            BotCommand(command="paper", description="Zapis paper bet"),
            BotCommand(command="results", description="Historia paper bet"),
            BotCommand(command="stats", description="Statystyki paper bettingu"),
            BotCommand(command="status", description="Status systemu"),
            BotCommand(command="settings", description="Ustawienia"),
            BotCommand(command="bankroll", description="Status bankrollu paper"),
            BotCommand(command="help", description="Pomoc"),
            BotCommand(command="id", description="Pokaż Telegram User ID"),
        ])
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        scheduler_task.cancel()
        try:
            await scheduler_task
        except asyncio.CancelledError:
            pass
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
