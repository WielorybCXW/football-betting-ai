# Status projektu — 0.1.0

## Zbudowane w kodzie

- SQLAlchemy + SQLite: fixture, odds quotes, predictions, paper bets, API cache/usage.
- Import wyników CSV, terminarza CSV i kursów CSV.
- API-Football adapter do fixtures/results z cache i lokalnym limitem 80 zapytań/dzień (konfigurowalnym).
- Klasyczny model Dixon–Coles / Poisson i rozkład wyników 0–10.
- Rynki 1X2, BTTS, over/under 2.5.
- Fair odds, EV, no-vig proportional normalization, audit gates.
- Paper bet snapshots z SQLite triggers append-only; settlement + ROI/prosty win rate.
- Walk-forward 1X2, Brier multiclass i Log Loss.
- Telegram bot aiogram 3 source: owner ID guard, menu inline, match/value/team/analysis/results/settings/status commands.
- Local 6-hour API refresh task (only if bot runs and API key exists).

## Testy faktycznie wykonane

- `python -m compileall -q app tests` — przechodzi.
- `pytest -q` — 10 testów przechodzi.
- CLI smoke test z SQLite: init DB, import wyników/terminarza/kursów, scan, walk-forward i stats. Dane testowe były syntetyczne, więc wynik testu NIE jest dowodem skuteczności predykcyjnej.
- End-to-end test lokalny: import ze zgodą model-training, predictions, de-vig/EV, audyt, paper bet, settlement.

## Nieprzetestowane / blokady

- Telegram polling: zależność aiogram nie była dostępna w środowisku roboczym i nie udało się jej pobrać z PyPI (brak sieci). Kod jest skompilowany składniowo, ale nie wykonano połączenia z Telegramem.
- API-Football: brak klucza użytkownika; live request i pokrycie lig nie zostały sprawdzone.
- Betclic: brak potwierdzonego publicznego feedu; tylko CSV z ręcznym potwierdzeniem.
- Realne ligowe dane, paper betting z realnymi kursami i wiarygodność modelu: nie testowano, nie ma jeszcze danych z prawami do modelowania.
- Brak benchmarku ROI/CLV, ensemble, kalibracji, pełnych modeli rynków, kuponów, live, dashboardu i komercyjnego wdrożenia.

## Klucz do dalszego uruchomienia

1. Cofnąć ujawniony token w BotFather i wygenerować nowy.
2. Lokalnie wstawić nowy token oraz Telegram User ID do `.env`.
3. Opcjonalnie skonfigurować API-Football key.
4. Dostarczyć historię, do której licencja wyraźnie pozwala na trening modelu.
5. Wprowadzać aktualne kursy Betclic z timestampem i potwierdzeniem.
6. Uruchomić paper betting przez odpowiednio długą próbę przed jakimikolwiek wnioskami o przewadze.
