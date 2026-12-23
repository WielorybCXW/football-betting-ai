# FOOTBALL BETTING AI — lokalny system analityczny

**Status wersji:** `0.1.0` — działający rdzeń statystyczny i baza lokalna; część integracji jest zablokowana do czasu konfiguracji źródeł i sekretów.

To nie jest gotowy komercyjny serwis bukmacherski. Projekt jest świadomie ustawiony w trybie **paper betting**: nie loguje się do Betclic, nie wykonuje zakładów i nie obiecuje zysków.

## 1. Bezpieczeństwo — zrób to przed uruchomieniem Telegrama

Token bota został ujawniony w rozmowie. Trzeba uznać go za skompromitowany.

1. Otwórz `@BotFather` w Telegramie.
2. Użyj `/revoke` i wybierz właściwego bota, aby unieważnić ujawniony token.
3. Wygeneruj nowy token w BotFather.
4. Skopiuj `.env.example` do `.env`.
5. Wklej nowy token wyłącznie do lokalnego `.env` jako `TELEGRAM_BOT_TOKEN`.
6. Uruchom bota raz i wyślij mu `/id`. Wartość ustaw lokalnie jako `TELEGRAM_OWNER_ID` i uruchom ponownie.
7. Nigdy nie commituj `.env`, nie wysyłaj go w czacie i nie umieszczaj kluczy w logach.

Oficjalny poradnik Telegrama zaleca traktować token jak hasło i wskazuje, że można go unieważnić przez BotFather: https://core.telegram.org/bots/tutorial.

## 2. Wymagania

- Python 3.12 lub nowszy.
- Komputer musi być włączony i mieć dostęp do internetu, jeśli bot ma pracować.
- Na początek SQLite zapisuje dane lokalnie w `data/football_betting_ai.db`.
- Bot Telegram używa `aiogram 3`.

## 3. Instalacja lokalna

### Windows

Uruchom `run_windows.bat`. Skrypt utworzy `.venv`, zainstaluje zależności, skopiuje `.env.example` do `.env` i utworzy bazę.

### Linux / macOS

```bash
./run_linux.sh
```

Albo ręcznie:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[test]'
cp .env.example .env
python -m app.cli init-db
```

Po instalacji edytuj `.env`.

## 4. Źródła danych

### A. API-Football — terminarz / wyniki

Utwórz konto i pobierz klucz z https://www.api-football.com/pricing. Plan bezpłatny jest obecnie opisany jako 100 żądań dziennie. W projekcie lokalny limit bezpieczeństwa wynosi domyślnie 80 żądań dziennie, aby zostawić rezerwę.

W `.env` ustaw `API_FOOTBALL_KEY`. Synchronizacja terminarza:

```bash
python -m app.cli sync-api-football --from 2026-12-23 --to 2026-12-30 --season 2026
```

Dostępność statystyk i kursów różni się zależnie od ligi i sezonu. Sam fakt, że endpoint istnieje, nie oznacza, że dana liga udostępnia xG, składy lub kursy. Dokumentacja opisuje m.in. 7-dniową historię pre-match odds i aktualizację co 3 godziny, ale faktyczne pokrycie musi być sprawdzone per liga i sezon. Obecny adapter synchronizuje wyłącznie terminarz i status/wynik spotkania. Nie importuje kursów API-Football do pola Betclic. Regulamin API-Football zakazuje odsprzedaży danych bez zgody i wskazuje na możliwe dodatkowe prawa lig / organizatorów; przed publikacją lub monetyzacją konieczna jest osobna weryfikacja licencji: https://www.api-football.com/terms.

### B. football-data.org — darmowy terminarz dla części lig

Plan darmowy obejmuje 12 rozgrywek, ma opóźnione wyniki/terminarze i limit 10 wywołań na minutę. Nie zapewnia pełnego zestawu wymaganych lig ani zaawansowanych danych kadrowych/statystycznych. Źródła: https://www.football-data.org/pricing oraz https://www.football-data.org/coverage. Nie jest obecnie zintegrowany.

### C. football-data.co.uk — historyczne wyniki

Pobierz plik CSV ręcznie z https://www.football-data.co.uk/downloadm.php. Import lokalny:

```bash
python -m app.cli import-results ./sciezka/do/pliku.csv --league PL --season 2025-2026
```

Importer technicznie dopuszcza format CSV podobny do football-data.co.uk, ale **domyślnie nie zezwala używać importu do dopasowywania modelu**. Flaga `--allow-model-training` ustawia zgodę tylko wtedy, gdy masz potwierdzone prawa do takiego wykorzystania z danego źródła. Nie ustawiaj jej dla danych football-data.co.uk bez odrębnej licencji/zgody obejmującej modelowanie AI. Nazwę ligi podaj tak samo dla terminarza i wyników, np. `PL`, `LALIGA`, `SERIE_A`. Nazwy drużyn muszą być zgodne z tym, co jest w CSV.

**Ograniczenia licencyjne:** football-data.co.uk opisuje zastosowanie jako prywatne, niekomercyjne badania / osobiste użycie, preferując ręczne pobieranie albo lekką automatyzację maksymalnie dwa razy w tygodniu. Serwis zastrzega, że dane nie są przeznaczone do projektów komercyjnych ani do projektów trenowania AI. Ten projekt nie pobiera tych danych automatycznie, a importer domyślnie blokuje użycie rekordów tego źródła do dopasowania modelu. Przed jakimkolwiek treningiem modelu na tych danych potrzebna jest odrębna zgoda obejmująca taki cel.

**Precyzja daty:** historyczne CSV często nie zawierają dokładnej godziny rozpoczęcia. Import zapisuje datę jako znacznik `12:00 UTC` i oznacza `kickoff_time_verified=false`. Takich rekordów nie należy wykorzystywać do analizy CLV ani rekonstrukcji składu dostępnego w danym momencie.

### D. Goalserve — płatna alternatywa

Goalserve oferuje feedy wyników, statystyk live, kontuzji, składów i kursów. Opublikowane ceny wskazują m.in. około 150 USD/mies. za live score, 200 USD za live stats, 250 USD za pre-match odds i 550 USD za pełny pakiet piłkarski. Jest okres próbny, ale nie jest to źródło z darmowym stałym planem: https://www.goalserve.com/en/sport-data-feeds/football-api/prices.

### E. Kursy Betclic — tylko ręczny import

Nie potwierdzono stabilnego, publicznie udokumentowanego API Betclic Polska. Nie ma scrapowania strony, obchodzenia logowania ani pobierania danych z zabezpieczonych endpointów.

Wypełnij `data/betclic_odds_template.csv`, a następnie:

```bash
python -m app.cli import-odds data/betclic_odds_template.csv
```

Ważne:

- `bookmaker` musi mieć wartość `Betclic`.
- `captured_at` musi zawierać strefę, np. `2026-12-23T12:15:00+01:00`.
- `verification_status` ustaw na `USER_CONFIRMED` wyłącznie wtedy, gdy ręcznie sprawdziłeś kurs w Betclic.
- Podaj wszystkie wyniki danego rynku, np. `HOME`, `DRAW`, `AWAY` dla 1X2 albo `YES`, `NO` dla BTTS. Bez kompletnego zestawu system zablokuje rekomendację, bo nie może usunąć marży.
- Kursy z innych firm nie zostaną przemianowane na Betclic.

Wzór CSV:

```csv
league,kickoff,home_team,away_team,market,selection,bookmaker,odds,captured_at,source,verification_status
PL,2026-12-27T16:30:00+01:00,Home FC,Away FC,1X2,HOME,Betclic,2.10,2026-12-23T12:15:00+01:00,manual-betclic,USER_CONFIRMED
```

To jest wyłącznie przykład struktury, nie rzeczywisty mecz ani kurs. Usuń go i wstaw własne zweryfikowane dane.

## 5. Import terminarza

Jeśli nie masz jeszcze API-Football, możesz przygotować terminarz ręcznie w `data/fixtures_template.csv`:

```csv
league,season,kickoff,home_team,away_team,source,external_id,status
PL,2026-2027,2026-12-27T16:30:00+01:00,Home FC,Away FC,manual,match-001,SCHEDULED
```

Następnie:

```bash
python -m app.cli import-fixtures data/fixtures_template.csv
```

To przykład pustego schematu danych — nie jest prawdziwym terminarzem.

## 6. Główne komendy

```bash
python -m app.cli init-db
python -m app.cli import-results pl.csv --league PL --season 2025-2026
python -m app.cli import-fixtures data/fixtures_template.csv
python -m app.cli import-odds data/betclic_odds_template.csv
python -m app.cli scan --days 7 --min-training 80
python -m app.cli settle
python -m app.cli stats
python -m app.cli backtest --league PL --min-train 150 --max-test 300
python -m app.cli bot
```

## 7. Model i zasady jakości

Wersja `0.1.0` wykorzystuje jeden model Dixon–Coles / Poisson dla rozkładu goli. Model pobiera do estymacji tylko rekordy, których metadane jawnie oznaczają `model_training_allowed=true`; domyślny import nie włącza takiego pozwolenia. Na jego podstawie wylicza:

- 1X2;
- BTTS;
- over/under 2.5 gola;
- fair odds.

Dla 1X2 i pozostałych wspieranych rynków wartość EV to `p * kurs - 1`. Marża jest proporcjonalnie usuwana z kompletnego zestawu kursów dla tego samego meczu, operatora i rynku.

Domyślny próg EV to 5%, ale sam EV nie wystarcza: rekomendacja wymaga minimum 150 meczów treningowych, jakości danych co najmniej `MODERATE`, aktualnego kursu Betclic, ręcznego potwierdzenia źródła i kompletnego zestawu kursów do usunięcia marży. To nadal nie jest dowód dodatniego ROI.

Historyczne wyniki zapisane w CSV nie zawierają wystarczających danych o xG, składach, kontuzjach i taktyce. W tej wersji nie udajemy, że model uwzględnia te zmienne.

## 8. Paper betting

Po wygenerowaniu prognoz i importowaniu kursów, Telegram pokazuje rekomendacje po przejściu audytu. Aby zapisać zakład testowy:

```text
/paper ID_PROGNOZY ID_KURSU [STAWKA_W_JEDNOSTKACH]
```

Domyślna stawka to 1 jednostka, limit pojedynczego wpisu to 2 jednostki. Rekord przechowuje snapshot prognozy i kursu z chwili decyzji. Wyniki rozlicza:

```bash
python -m app.cli settle
```

Nie ma jeszcze zarządzania rzeczywistym bankrollem w PLN, Kellym ani portfelem ekspozycji. Nie wykonuje się żadnych realnych zakładów.

## 9. Telegram

Po skonfigurowaniu `.env` uruchom:

```bash
python -m app.cli bot
```

Wersja zawiera prywatne menu inline i komendy `/today`, `/tomorrow`, `/fixtures`, `/team`, `/value`, `/singles`, `/btts`, `/corners`, `/cards`, `/analysis`, `/paper`, `/results`, `/stats`, `/roi`, `/bankroll`, `/settings`, `/status`, `/live`, `/coupons`, `/help`, `/id`. Wszystkie operacje poza `/id` wymagają zgodnego `TELEGRAM_OWNER_ID`.

Automatyczny refresh API-Football jest uruchamiany co 6 godzin tylko wtedy, gdy `API_FOOTBALL_KEY` istnieje. Proces działa wyłącznie, gdy bot i komputer są uruchomione. Powiadomienia z typami nie są jeszcze automatycznie wysyłane.

## 10. Testy

```bash
pytest -q
```

Testy obejmują formuły EV, usuwanie marży, dopasowanie modelu, sumowanie prawdopodobieństw, odcięcie danych przyszłych oraz importer CSV.

## 11. Znane ograniczenia / BLOCKED

- Automatyczny feed kursów Betclic: **BLOCKED**.
- Pełne dane o xG, składach, kontuzjach i taktyce dla wszystkich lig: **BLOCKED**.
- Modele rożnych, kartek, strzałów i statystyk zawodników: **BLOCKED**.
- Model live: **BLOCKED**.
- AKO z symulacją zależności między rynkami: **BLOCKED**.
- Historyczne Betclic odds i wiarygodny test ROI / CLV: **BLOCKED**.
- Ensemble i kalibracja Platt/isotonic: **BLOCKED**.
- Dashboard webowy i CSV eksport historii: **BLOCKED**.
- Automatyczne alerty i dzienny scheduler powiadomień: **PARTIAL** — odświeżanie danych działa co 6 h przy włączonym bocie i ustawionym API key; brak alertów publikacyjnych.
- Hosting 24/7 za 0 zł: **BLOCKED** — rekomendowany jest lokalny komputer; musi być stale włączony.

## 12. Odpowiedzialne użycie

Wyniki modeli są estymacjami, nie gwarancjami. Zacznij od paper bettingu i dużej próby out-of-sample; nie zwiększaj stawek w celu odrabiania strat. System ma charakter analityczny i nie wykonuje transakcji.
