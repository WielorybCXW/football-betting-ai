from __future__ import annotations

import html
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy import select

from app.config.settings import get_settings
from app.db import SessionLocal
from app.engines.paper_betting import paper_stats, record_paper_bet
from app.engines.prediction_service import scan_upcoming
from app.engines.value_service import find_value_candidates
from app.models.schema import Fixture, OddsQuote, Prediction, PaperBet

router = Router()


def _allowed(user_id: int) -> bool:
    owner_id = get_settings().telegram_owner_id
    return owner_id is not None and user_id == owner_id


async def _guard(message: Message) -> bool:
    if message.from_user is None:
        return False
    if not _allowed(message.from_user.id):
        await message.answer("Dostęp ograniczony do właściciela. Użyj /id, aby odczytać swój Telegram User ID, a następnie ustaw TELEGRAM_OWNER_ID lokalnie.")
        return False
    return True


def _menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Dzisiejsze mecze", callback_data="menu:today"), InlineKeyboardButton(text="Jutrzejsze mecze", callback_data="menu:tomorrow")],
        [InlineKeyboardButton(text="Najlepsze value", callback_data="menu:value"), InlineKeyboardButton(text="Wyniki paper betting", callback_data="menu:stats")],
        [InlineKeyboardButton(text="Status systemu", callback_data="menu:status"), InlineKeyboardButton(text="Pomoc", callback_data="menu:help")],
    ])


def _fixture_line(f: Fixture, tz: ZoneInfo) -> str:
    dt = f.kickoff_utc.replace(tzinfo=timezone.utc) if f.kickoff_utc.tzinfo is None else f.kickoff_utc
    return (f"<b>#{f.id}</b> {html.escape(f.home_team)} – {html.escape(f.away_team)}\n"
            f"{html.escape(f.league)} | {dt.astimezone(tz).strftime('%d.%m %H:%M')}\n")


async def _send_fixtures(message: Message, day_offset: int) -> None:
    settings = get_settings()
    tz = ZoneInfo(settings.timezone)
    now = datetime.now(tz)
    target = (now + timedelta(days=day_offset)).date()
    with SessionLocal() as session:
        rows = session.scalars(select(Fixture).where(Fixture.status == "SCHEDULED").order_by(Fixture.kickoff_utc)).all()
        rows = [f for f in rows if (f.kickoff_utc.replace(tzinfo=timezone.utc) if f.kickoff_utc.tzinfo is None else f.kickoff_utc).astimezone(tz).date() == target]
    title = "Dzisiejsze mecze" if day_offset == 0 else "Jutrzejsze mecze"
    if not rows:
        await message.answer(f"<b>{title}</b>\nBrak spotkań w lokalnej bazie danych na {target:%d.%m.%Y}. Wykonaj synchronizację terminarza.")
        return
    lines = [f"<b>{title} — {target:%d.%m.%Y}</b>"] + [_fixture_line(f, tz) for f in rows[:30]]
    await message.answer("\n".join(lines))


async def _send_value(message: Message, market: str | None = None) -> None:
    with SessionLocal() as session:
        candidates = find_value_candidates(session)
        candidates = [c for c in candidates if c["audit"].publishable and (market is None or c["prediction"].market == market)]
        if not candidates:
            await message.answer("<b>BRAK WARTOŚCIOWYCH OKAZJI</b>\nNie ma obecnie rekomendacji spełniających filtry jakości. Wymagany jest aktualny kurs Betclic, jego potwierdzenie, odpowiednia próba i EV powyżej progu. Kursy innych bukmacherów nie są traktowane jako Betclic.")
            return
        lines = ["<b>Zweryfikowane kandydatury — nie są gwarancją wyniku</b>"]
        for c in candidates[:8]:
            f, p, q, v = c["fixture"], c["prediction"], c["quote"], c["value"]
            lines.append(
                f"<b>#{f.id} {html.escape(f.home_team)} – {html.escape(f.away_team)}</b>\n"
                f"{html.escape(f.league)} | {html.escape(p.market)} {html.escape(p.selection)}\n"
                f"Betclic {q.decimal_odds:.2f} | p={p.probability:.1%} | fair={p.fair_odds:.2f} | EV={v.expected_value:.1%}\n"
                f"Predykcja #{p.id} / kurs #{q.id} | jakość {p.data_quality} | age {c['odds_age_hours']:.1f}h"
            )
        await message.answer("\n\n".join(lines))


@router.message(Command("id"))
async def command_id(message: Message) -> None:
    user_id = message.from_user.id if message.from_user else "brak"
    await message.answer(f"Twój Telegram User ID: <code>{user_id}</code>\nWpisz tę wartość do TELEGRAM_OWNER_ID w lokalnym pliku .env. Ten endpoint nie daje dostępu do danych bota.")


@router.message(Command("start", "menu"))
async def command_start(message: Message) -> None:
    if not await _guard(message):
        return
    await message.answer("<b>FOOTBALL BETTING AI</b>\nSystem analityczny w trybie paper-only. Typy i statystyki nie gwarantują zysku.", reply_markup=_menu_keyboard())


@router.message(Command("help"))
async def command_help(message: Message) -> None:
    if not await _guard(message):
        return
    await message.answer("""<b>Komendy</b>
/today — mecze dzisiaj
/tomorrow — mecze jutro
/fixtures — najbliższe mecze
/value — kandydaci value (tylko potwierdzony Betclic)
/btts — rynek BTTS
/corners — zablokowane: brak modelu i danych
/cards — zablokowane: brak modelu i danych
/analysis ID — analiza zapisana w bazie
/paper PREDICTION_ID ODDS_ID — zapisz paper bet
/results — ostatnie zakłady paper
/stats lub /roi — statystyki paper bettingu
/bankroll — saldo nie jest ustawiane automatycznie
/live — status danych live
/coupons — status generatora AKO
/status — status integracji
/id — odczytaj swój Telegram ID

Dane i kursy muszą pochodzić ze wskazanego źródła. Nie wykonuję zakładów.""")


@router.message(Command("today"))
async def command_today(message: Message) -> None:
    if await _guard(message):
        await _send_fixtures(message, 0)


@router.message(Command("tomorrow"))
async def command_tomorrow(message: Message) -> None:
    if await _guard(message):
        await _send_fixtures(message, 1)


@router.message(Command("fixtures"))
async def command_fixtures(message: Message) -> None:
    if not await _guard(message):
        return
    with SessionLocal() as session:
        rows = session.scalars(select(Fixture).where(Fixture.status == "SCHEDULED").order_by(Fixture.kickoff_utc).limit(25)).all()
        if not rows:
            await message.answer("Brak terminarza. Dodaj fixtures CSV lub skonfiguruj API-Football.")
            return
        tz = ZoneInfo(get_settings().timezone)
        await message.answer("<b>Najbliższe spotkania</b>\n\n" + "\n".join(_fixture_line(x, tz) for x in rows))


@router.message(Command("value", "singles"))
async def command_value(message: Message) -> None:
    if await _guard(message):
        await _send_value(message)




@router.message(Command("team"))
async def command_team(message: Message) -> None:
    if not await _guard(message):
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2 or not parts[1].strip():
        await message.answer("Użycie: /team NAZWA_DRUŻYNY")
        return
    team = parts[1].strip()
    with SessionLocal() as session:
        rows = session.scalars(select(Fixture).where(
            Fixture.status == "FINISHED",
            Fixture.home_goals.is_not(None),
            Fixture.away_goals.is_not(None),
            ((Fixture.home_team == team) | (Fixture.away_team == team)),
        ).order_by(Fixture.kickoff_utc.desc()).limit(15)).all()
    if not rows:
        await message.answer("Brak zakończonych meczów tej drużyny w lokalnej bazie. Sprawdź pisownię nazwy albo zaimportuj historię.")
        return
    played = wins = draws = losses = gf = ga = 0
    for row in rows:
        is_home = row.home_team == team
        scored = row.home_goals if is_home else row.away_goals
        conceded = row.away_goals if is_home else row.home_goals
        gf += int(scored or 0)
        ga += int(conceded or 0)
        played += 1
        wins += int(scored > conceded)
        draws += int(scored == conceded)
        losses += int(scored < conceded)
    await message.answer(
        f"<b>Profil wynikowy: {html.escape(team)}</b>\nPróba: ostatnie {played} meczów\n"
        f"W-D-L: {wins}-{draws}-{losses} | gole: {gf}:{ga} | gole/mecz: {gf/played:.2f}:{ga/played:.2f}\n"
        "To profil wyłącznie wynikowy. Brak xG, składu, kontuzji i automatycznej analizy taktycznej."
    )


@router.message(Command("settings"))
async def command_settings(message: Message) -> None:
    if not await _guard(message):
        return
    settings = get_settings()
    await message.answer(
        f"<b>Ustawienia lokalne</b>\nStrefa: {html.escape(settings.timezone)}\n"
        f"Minimalne EV: {settings.min_value_ev:.1%}\nMaksymalny wiek kursu: {settings.max_odds_age_hours} h\n"
        f"Limit API-Football: {settings.api_football_daily_budget}/dzień\n"
        "Zmiany wykonuj w lokalnym pliku .env i uruchom bota ponownie."
    )


@router.message(Command("btts"))
async def command_btts(message: Message) -> None:
    if await _guard(message):
        await _send_value(message, "BTTS")


@router.message(Command("corners", "cards"))
async def command_blocked_markets(message: Message) -> None:
    if await _guard(message):
        await message.answer("<b>BLOCKED</b> — moduł nie generuje prognoz rożnych ani kartek, ponieważ nie ma jeszcze wiarygodnego, przetestowanego modelu i pokrycia danych. Nie zastępuję brakujących danych szacunkiem.")


@router.message(Command("analysis"))
async def command_analysis(message: Message) -> None:
    if not await _guard(message):
        return
    parts = (message.text or "").split()
    if len(parts) != 2 or not parts[1].isdigit():
        await message.answer("Użycie: /analysis ID_MECZU")
        return
    with SessionLocal() as session:
        fixture = session.get(Fixture, int(parts[1]))
        if fixture is None:
            await message.answer("Nie znaleziono meczu o takim ID.")
            return
        preds = session.scalars(select(Prediction).where(Prediction.fixture_id == fixture.id).order_by(Prediction.created_at.desc())).all()
        latest = {}
        for p in preds:
            latest.setdefault((p.market, p.selection), p)
        lines = [f"<b>{html.escape(fixture.home_team)} – {html.escape(fixture.away_team)}</b>",
                 f"{html.escape(fixture.league)} | {fixture.kickoff_utc}",
                 f"Źródło meczu: {html.escape(fixture.source)}"]
        if not latest:
            lines.append("Brak prognozy. Uruchom skanowanie po imporcie historii.")
        for p in latest.values():
            lines.append(f"{p.market} {p.selection}: {p.probability:.1%} | fair {p.fair_odds:.2f} | {p.data_quality} | model {p.model_version}")
        lines.append("Ograniczenia: model wyniku bramkowego; bez automatycznego kontekstu kadrowego, xG, taktyki i kursów Betclic.")
        await message.answer("\n".join(lines))


@router.message(Command("paper"))
async def command_paper(message: Message) -> None:
    if not await _guard(message):
        return
    parts = (message.text or "").split()
    if len(parts) not in {3, 4} or not parts[1].isdigit() or not parts[2].isdigit():
        await message.answer("Użycie: /paper ID_PROGNOZY ID_KURSU [STAWKA_W_JEDNOSTKACH] (maks. 2u)")
        return
    try:
        stake = float(parts[3].replace(",", ".")) if len(parts) == 4 else 1.0
        with SessionLocal() as session:
            bet = record_paper_bet(session, int(parts[1]), int(parts[2]), stake)
        await message.answer(f"Zapisano paper bet #{bet.id}, kurs {bet.odds_at_pick:.2f}, stawka {bet.stake_units:.2f}u. Rekord z momentu decyzji jest niezmienny.")
    except (ValueError, TypeError) as exc:
        await message.answer(f"Nie zapisano: {html.escape(str(exc))}")


@router.message(Command("results"))
async def command_results(message: Message) -> None:
    if not await _guard(message):
        return
    with SessionLocal() as session:
        bets = session.scalars(select(PaperBet).order_by(PaperBet.created_at.desc()).limit(15)).all()
        if not bets:
            await message.answer("Brak zapisanych paper bets.")
            return
        lines = [f"#{b.id} | {b.status} | kurs {b.odds_at_pick:.2f} | {b.stake_units:.2f}u | P/L {b.pnl_units if b.pnl_units is not None else '—'}" for b in bets]
        await message.answer("<b>Ostatnie paper bets</b>\n" + "\n".join(lines))


@router.message(Command("stats", "roi"))
async def command_stats(message: Message) -> None:
    if not await _guard(message):
        return
    with SessionLocal() as session:
        s = paper_stats(session)
    await message.answer(
        f"<b>Paper betting</b>\nŁącznie: {s['total']} | rozliczone: {s['settled']} | trafione: {s['wins']}\n"
        f"Win rate: {s['win_rate']:.1%} | stawki: {s['staked_units']:.2f}u | P/L: {s['profit_units']:.2f}u | ROI: {s['roi']:.1%}\n"
        "Wynik jest opisowy; przed dużą próbą nie należy wyciągać wniosków o przewadze."
    )


@router.message(Command("bankroll"))
async def command_bankroll(message: Message) -> None:
    if await _guard(message):
        await message.answer("Bankroll nie jest ustawiony. System nie wymyśla salda ani stawek w PLN. Obecny paper betting używa jednostek testowych i limitu 2u na rekord.")


@router.message(Command("coupons"))
async def command_coupons(message: Message) -> None:
    if await _guard(message):
        await message.answer("<b>BLOCKED</b> — generator AKO nie jest aktywny. Nie będę mnożyć prawdopodobieństw ani łączyć zdarzeń zależnych bez zwalidowanego rozkładu wspólnego. Single i paper betting są oddzielone od kuponów.")


@router.message(Command("live"))
async def command_live(message: Message) -> None:
    if await _guard(message):
        await message.answer("<b>BLOCKED</b> — nie skonfigurowano i nie zwalidowano strumienia live. Brak danych nie jest zastępowany symulacją.")


@router.message(Command("status"))
async def command_status(message: Message) -> None:
    if not await _guard(message):
        return
    from sqlalchemy import func
    from app.models.schema import ApiUsage
    with SessionLocal() as session:
        fixtures = session.scalar(select(func.count(Fixture.id))) or 0
        results = session.scalar(select(func.count(Fixture.id)).where(Fixture.status == "FINISHED")) or 0
        quotes = session.scalar(select(func.count(OddsQuote.id))) or 0
        preds = session.scalar(select(func.count(Prediction.id))) or 0
        bets = session.scalar(select(func.count(PaperBet.id))) or 0
        today = datetime.now(timezone.utc).date().isoformat()
        api_calls = session.scalar(select(func.count(ApiUsage.id)).where(ApiUsage.utc_day == today)) or 0
    settings = get_settings()
    await message.answer(
        f"<b>Status</b>\nFixtures: {fixtures} (zakończone: {results})\nKursy: {quotes} | prognozy: {preds} | paper bets: {bets}\n"
        f"API-Football: {'skonfigurowane' if settings.api_football_key else 'brak klucza'} | wywołania dziś: {api_calls}/{settings.api_football_daily_budget}\n"
        f"Telegram owner ID: {'ustawiony' if settings.telegram_owner_id else 'BRAK'}\n"
        "Betclic: tylko import ręczny; automatyczny feed niepotwierdzony.\nLive: BLOCKED | AKO: BLOCKED | model kart/rożnych: BLOCKED"
    )


@router.callback_query(F.data.startswith("menu:"))
async def menu_callback(callback: CallbackQuery) -> None:
    if callback.from_user is None or not _allowed(callback.from_user.id):
        await callback.answer("Brak dostępu", show_alert=True)
        return
    await callback.answer()
    if callback.message is None:
        return
    action = callback.data.split(":", 1)[1]
    if action == "today":
        await _send_fixtures(callback.message, 0)
    elif action == "tomorrow":
        await _send_fixtures(callback.message, 1)
    elif action == "value":
        await _send_value(callback.message)
    elif action == "stats":
        with SessionLocal() as session:
            s = paper_stats(session)
        await callback.message.answer(f"Paper betting: {s['settled']} rozliczonych | ROI {s['roi']:.1%} | P/L {s['profit_units']:.2f}u")
    elif action == "status":
        await callback.message.answer("Użyj /status, aby zobaczyć szczegółowy status integracji.")
    else:
        await callback.message.answer("Użyj /help, aby zobaczyć dostępne komendy.")
