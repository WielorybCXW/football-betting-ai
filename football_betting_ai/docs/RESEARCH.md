# Research źródeł i wdrożenia — 23.12.2026

## Dostawcy danych

| Dostawca | Dostęp bezpłatny / cena widoczna | Co daje | Ograniczenia / decyzja |
|---|---|---|---|
| football-data.co.uk | CSV bez opłat | Historyczne wyniki i kursy, wiele sezonów i lig; kursy otwarcia/zamknięcia w nowszych sezonach | Do prywatnego, niekomercyjnego użytku; ręczne pobieranie lub lekka automatyzacja max 2 razy/tydzień; bez komercyjnego / AI training use bez licencji. Tylko lokalny importer CSV; rekordy domyślnie wyłączone z dopasowania modelu, aby nie naruszać ograniczenia AI-training. |
| API-Football | Free: 100 requests/day | Fixtures, results, leagues, teams, stats, lineups, injuries, odds endpoints | Dostęp do sezonów i faktyczne pokrycie funkcji zależą od ligi/sezonu; dokumentacja pokazuje m.in. 7-dniową historię pre-match odds i aktualizacje co 3 h. Regulamin zabrania odsprzedaży danych i zastrzega prawa lig/organizatorów. Wybrany jako opcjonalny feed terminarza dla prywatnego projektu; przed publikacją/komercjalizacją wymagana analiza licencji. |
| Sportmonks | Free forever: 4 leagues, 180 requests/hour | API JSON; duża liczba endpointów | Dwie ligi stałe (Dania, Szkocja) i dwie rotujące; add-ons (m.in. odds/xG) paid. Strona free plan nie zawiera jednoznacznego, opublikowanego zdania o komercyjnym użyciu. Nie pokrywa wymaganych lig. |
| TheStatsAPI | 7-day trial; Starter $50/mo | Fixtures, results, stats, xG, historical data, odds; 150 competitions in base coverage | Nie mieści się w budżecie 0 zł po trialu; wymienieni operatorzy to m.in. Bet365, Pinnacle, Paddy Power, Betfair/Kambi — brak potwierdzenia Betclic. |
| football-data.org | Free forever: 12 competitions, 10 calls/min | Fixtures, results, tables, delayed scores/schedules | Nie zapewnia pełnej listy 10 lig ani zaawansowanych statystyk; składy/squads, głębsza historia i live są płatne. Może być alternatywnym darmowym terminarzem tylko dla pokrytych rozgrywek. |
| Goalserve | Trial; płatne feedy | Wyniki, live stats, injuries, lineups, pre-match/in-play odds, wiele rynków | Opublikowane ceny pokazują m.in. $150/mies. za live score, $200 za live stats, $250 za pregame odds lub $550 za full soccer package. Nie mieści się w 0 zł/mies. |
| The Odds API | Free tier: 25/day | Sports odds | Opisany free tier obejmuje NBA i MLB, nie football; nie jest źródłem do tego projektu. |
| TheSportsDB | Public key `123`, 30 requests/min | Podstawowe dane sportowe i metadane | Nie zapewnia wymaganej jakości/statystyk xG, Betclic odds i archiwum potrzebnego do backtestingu; nie wybrano jako źródła modelowego. |

## Warunki danych i prawa

Regulamin API-Football zakazuje odsprzedaży feedu bez zgody i podkreśla, że dane lig/federacji/organizatorów mogą podlegać dodatkowym ograniczeniom. Dlatego nie wolno traktować dostępu do endpointu jako automatycznej licencji na publikowanie danych w płatnym produkcie. Aktualne warunki trzeba sprawdzić przed jakimkolwiek wdrożeniem komercyjnym.

## Kursy Betclic

W researchu nie potwierdzono stabilnego publicznego API Betclic Polska ani udokumentowanego feedu dla tego projektu. Wdrożenie jest więc ręczne: CSV z nazwą operatora, rynkiem, selekcją, kursem i timestampem. Nie ma scrapowania, logowania ani obchodzenia zabezpieczeń. Import nie deklaruje, że dane są prawdziwe — użytkownik musi sam potwierdzić kurs w serwisie i ustawić `USER_CONFIRMED`.

## Hosting

- Render Free: usługi web usypiają się po okresie bez ruchu; darmowe workers, cron jobs i persistent disks nie są dostępne. Nie jest to stabilny host dla bota pollingowego z lokalną bazą.
- PythonAnywhere Free: aktualna dokumentacja wskazuje 100 CPU seconds, 512 MiB dysku, jedną aplikację web i limit wygasania; darmowe scheduled tasks są ograniczone do starszych kont.
- Decyzja: lokalne uruchomienie na komputerze. Gdy komputer śpi lub jest wyłączony, bot i scheduler nie działają. SQLite zachowuje dane na dysku.

## Zakres techniczny wersji 0.1.0

Zbudowane: SQLite/SQLAlchemy, importer CSV wyników i terminarza (zgoda na model fitting domyślnie wyłączona), importer kursów, adapter terminarza API-Football, cache i lokalny limit wywołań, Dixon–Coles/Poisson, rynki 1X2/BTTS/O-U 2.5, fair odds, EV, proporcjonalne usuwanie marży, reguły audytu, immutable paper bet snapshot, settlement, podstawowe ROI i walk-forward 1X2, bot aiogram 3 (kod źródłowy).

Niezaimplementowane / zablokowane: pełen football intelligence, xG feed, składy i absencje, modele rożnych/kartek/strzałów, ensemble, kalibracja, Monte Carlo korelacji kuponów, kupony AKO, live, historyczny Betclic odds, CLV, dashboard, alerty automatyczne i hosting 24/7.

## Źródła sprawdzone

- football-data.co.uk: https://www.football-data.co.uk/downloadm.php oraz zasady użycia https://www.football-data.co.uk/contact.php
- API-Football pricing: https://www.api-football.com/pricing
- API-Football documentation: https://www.api-football.com/documentation-v3
- API-Football terms: https://www.api-football.com/terms
- Sportmonks free plan: https://www.sportmonks.com/football-api/free-plan/
- TheStatsAPI overview/pricing: https://www.thestatsapi.com/football-api oraz https://www.thestatsapi.com/compare/best-football-api
- football-data.org pricing / coverage: https://www.football-data.org/pricing oraz https://www.football-data.org/coverage
- Goalserve description / pricing: https://www.goalserve.com/en/sport-data-feeds/football-api/description oraz https://www.goalserve.com/en/sport-data-feeds/football-api/prices
- The Odds API pricing: https://theoddsapi.com/pricing
- TheSportsDB API: https://www.thesportsdb.com/API.php
- Render free limits: https://render.com/docs/free
- PythonAnywhere free limits: https://help.pythonanywhere.com/pages/FreeAccountsFeatures/
- Telegram bot token safety: https://core.telegram.org/bots/tutorial
