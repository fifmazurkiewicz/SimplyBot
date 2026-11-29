# Niezależny implementation-review — CORE-02 + MIG-05 (klasyfikator)

Reviewer: Claude (Sonnet 5.5), sesja niezależna od autora zmiany.
Zakres: `origin/feat/s1-classifier` @ 9af9f25 vs baza e0ccc3f (PR #3), 50 plików.
Metoda: `git fetch` + `git diff/show` na zdalnym branchu, bez checkoutu. Testy w tymczasowym
`git worktree --detach` (usunięty). Brak klucza OpenRouter w środowisku, żadnych płatnych wywołań.
Ograniczenie: Graft MCP nie połączył się (CONNECTION_CLOSED), więc zamiast niego użyłem
`git show` i `rg`. Nie sprawdzałem CI (`gh run`), bo review obejmuje kod i dowody w repo.

## Weryfikacja uruchomiona
- `env -u OPENROUTER_API_KEY uv run pytest -q`: 112 passed, 30 subtests. Zgadza się z evidence.md.
- `ruff check`, `ruff format --check`, `mypy` (44 pliki): czysto.
- Ręczna sonda `Prediction.model_validate` (patrz REV-02): potwierdza odrzucanie całej odpowiedzi
  przy slocie spoza intencji oraz przy `search_query` > 500 znaków.

## Werdykt: **approve po poprawkach**
Rdzeń jest solidny i spełnia najtrudniejsze wymagania zadania: ochronę budżetu, brak wycieku
klucza, lokalny routing i walidację odpowiedzi modelu. Jest jedna rozbieżność z ADR 0001 §3
(REV-01), którą trzeba zamknąć poprawką albo jawnym, udokumentowanym ryzykiem właściciela. Reszta
to usterki średnie i drobne. Nie znalazłem blockera dla budżetu ani bezpieczeństwa klucza.

## Ustalenia (od najpoważniejszych)

### REV-01 — major — surowa wypowiedź idzie do OpenRoutera bez redakcji PII (sprzeczność z ADR §3)
- Miejsce: `services/bot-core/src/bot_core/openrouter.py:52-53` (`{"role":"user","content": text}`),
  `llm_classifier.py:157-160`.
- Problem: ADR 0001 §3 (tabela granic, wiersz „bot-core → LLM”) mówi „wypowiedź (po redakcji
  PII)”. Punkt „Redakcja PII” mówi: numery kart, IBAN, PESEL, e-mail i telefon są redagowane
  „w transkrypcie, logach i promptach”. W `bot_core` nie ma żadnej redakcji (`rg redact|mask`
  trafia tylko w komentarz w `safe_query`). Design.md zawęził redakcję do „granicy wiedzy”, co
  jest słabsze niż ADR. Nigdzie nie zapisano odstępstwa od ADR.
- Scenariusz: rozmówca dyktuje „mój PESEL 44051401359, karta 4111 1111 1111 1111”. Całość trafia
  do zewnętrznego dostawcy (OpenRouter i Google). Dane są fikcyjne (D-72), ale kontrakt ADR
  jest złamany. Tak samo będzie z prawdziwymi danymi po wyjściu z MVP.
- Poprawka (jedna z dwóch):
  (a) Dodać wąski redaktor PESEL/IBAN/numer karty/e-mail/telefon przed `complete()`. Zostawić
  kontrolowaną ekstrakcję `card_last4` (4 cyfry), np. maskując tylko ciągi ≥ 8 cyfr. Dodać test
  z syntetycznym PESEL/kartą, który sprawdza treść żądania w `MockTransport`.
  (b) Albo właściciel jawnie akceptuje odstępstwo (D-72, dane fikcyjne) z terminem ponownej
  oceny. Wtedy zapisać `Skip` w review-decisions.md i poprawić ADR/docs.
  Test `test_search_query_cannot_forward_personal_data…` chroni tylko `search_query`, nie
  wypowiedź.

### REV-02 — major (dostępność) — jedno nadmiarowe pole modelu unieważnia całą klasyfikację
- Miejsce: `llm_classifier.py:78-87` (`check_catalog`), `:76` (`search_query` `max_length=500`),
  `:164-166`.
- Problem: odpowiedź z poprawną intencją jest odrzucana w całości, gdy model doda slot, którego
  intencja nie dopuszcza (np. `channel` przy `access_blocked`, `failed_attempts` przy
  `login_problem`). Tak samo, gdy `search_query` (pole, które kod i tak ignoruje) ma ponad 500
  znaków. Dane z raportu: 3 z 4 błędów to `invalid classification` (INT-007, INT-026, INT-028).
  To teksty typu „Aplikacja pisze, że dostęp został zablokowany”. Prawdopodobna przyczyna to
  `channel` przy `access_blocked`, zgodnie z moją sondą. Nie mam na to dowodu z surowych odpowiedzi
  modelu, bo raport ich celowo nie zawiera.
- Scenariusz: użytkownik pisze o blokadzie, a słyszy „problem techniczny”. Nie ma retry (słusznie),
  więc 2,5% poprawnych zapytań w gold nie dostaje intencji.
- Poprawka: odrzucać całość tylko przy złamaniu bezpieczeństwa (nieznana intencja, obce pole,
  NaN, zła struktura). Sloty niedozwolone dla intencji odrzucać pojedynczo (dropować i opcjonalnie
  oznaczyć w logu licznikiem bez treści). Usunąć wymagane, nieużywane `search_query` ze schematu
  albo przestać go walidować. Oszczędza to też tokeny wyjścia. Przy 4 błędach z 160 to także
  uczciwa poprawka metryki, więc po zmianie eval można powtórzyć dopiero za zgodą właściciela
  (ledger blokuje replay).

### REV-03 — medium — brak limitu wydatków i tempa w ścieżce online (abuse)
- Miejsce: `llm_classifier.py:185-193` (`OpenRouterClient` bez `budget`), `turns.py` (`to_thread`).
- Problem: ochrona budżetu (rezerwa przed POST, ledger) dotyczy wyłącznie `evaluate.py`. Domyślny
  backend to `openrouter`, a endpoint tur nie ma limitu na rozmowę ani dzienny limit wydatków.
  Każda tura to płatne wywołanie. Brak rate limitu na `/turns`.
- Scenariusz: ktoś z dostępem do zlokalnego lub zdalnego bot-core pętlą tury po 2000 znaków i
  zużywa kredyt klucza OpenRouter. Przy `timeout_classify_s` wątek roboczy żyje dalej (patrz
  REV-05), a koszt nie jest liczony.
- Poprawka: minimum to udokumentowany limit kredytu na kluczu OpenRouter w
  `docs/installation.md`, plus test lub note w testing-strategy (scenariusz nadużycia). Lepiej
  prosty licznik tur na `conversation_id` albo dzienny cap kosztu w procesie z `usage.cost`.
  Pełne rozwiązanie może należeć do CORE-14, ale trzeba to zapisać jako świadome odroczenie.

### REV-04 — medium — sztywny cap ceny równy aktualnemu cennikowi (kruchy w produkcji)
- Miejsce: `openrouter.py:12-14, 70-78` (`max_price` = `INPUT_PRICE`/`OUTPUT_PRICE`).
- Problem: cap jest dokładnie równy dzisiejszej cenie (0.825 / 4.125). Dowód jest w repo: obie
  odrzucone próby eval skończyły się HTTP 400, bo caps 0.75/3.75 wykluczały cenę. Każda
  podwyżka ceny u dostawcy wyłączy klasyfikator dla wszystkich użytkowników z komunikatem
  „technical problem”. Rezerwa budżetu liczona z tych samych stałych działa wtedy poprawnie, ale
  availability już nie.
- Poprawka: trzymać ceny i model w jednym miejscu (settings, a nie literały), dać świadomy zapas
  (np. +10–20%) i liczyć rezerwę z capu, nie z cennika. Dopisać do `docs/installation.md`, że
  podwyżka wymaga zmiany. Zmiana nie osłabia ochrony budżetu, bo rezerwa idzie za capem.
  Przy okazji: `OPENROUTER_MODEL` w `.env.example` jest martwą zmienną (kod używa stałej
  `MODEL`). Komentarz to mówi, ale zmienna nadal wprowadza w błąd.

### REV-05 — minor — timeout etapu nie anuluje płatnego wątku, a httpx liczy czas per operacja
- Miejsce: `turns.py` `_resolve`: `asyncio.wait_for(asyncio.to_thread(...), 2 s)`,
  `openrouter.py:87-92` (`timeout=self.timeout`).
- Problem: `wait_for` porzuca wątek, ale POST trwa dalej. W httpx `timeout=2.0` to osobne limity
  connect/read/write/pool, nie łączny czas żądania. Wątek może więc działać dłużej niż 2 s i
  zająć miejsce w domyślnej puli (limit około 32 wątków w Pythonie 3.12). Przy fali wolnych
  odpowiedzi kolejne tury czekają w kolejce na wątek, a ich zegar już biegnie.
- Poprawka: łączny termin przez `httpx.Timeout(2.0, connect=…)` oraz osobny, ograniczony executor
  albo semafor dla klasyfikatora. Test: N wolnych tur nie blokuje następnej ponad deadline.

### REV-06 — minor — metryki eval: wartości dla etykiet bez próbek
- Miejsce: `evaluate.py:144-146`.
- Problem: `precision = tp / max(tp+fp, 1)` i `recall = tp / max(tp+fn, 1)` dają 0, gdy mianownik
  to 0. Wtedy wartość powinna być „n/a”. Obecnie 0 wygląda jak fatalny wynik, a nie brak próbek.
  Dla gold v1.1 każda etykieta ma wiersze, więc raport 97,5% nie jest przez to zafałszowany.
  Mianowniki accuracy, slotów i dopytania to `len(rows)`, więc błędy i niedokończone wiersze
  są poprawnie liczone (sprawdziłem: wiersz bez wyniku to `predicted=set()`, brak klucza `clarify`).
- Poprawka: zwracać `None` dla pustego mianownika. Dodać test z etykietą bez wystąpień.
- Do raportu dopisać: `multi_total=10`, więc „multi 100%” to 10/10. Przedział ufności jest szeroki.
  Roadmapa pisze „multi 10/10”, to jest uczciwe.

### REV-07 — minor — `task_cost_upper_bound_usd` pomija rezerwy wpisów `unbilled`
- Miejsce: `evaluate.py:305-309`, `reports/core-02-budget.json` (2 wpisy `unbilled`).
- Problem: górna granica (0.26409975 USD) = wcześniejsza rezerwa + koszt + otwarte rezerwy.
  Dwa ręcznie uzgodnione wpisy (0.006318 i 0.0069267) mają `cost "0"` i nie wchodzą do sumy.
  Evidence (l. 25 i 105) uzasadnia „niezafakturowane” sprawdzeniem `GET /key` i zgodą
  koordynatora. Pozostaje drobna niespójność: nazwa pola sugeruje konserwatywną granicę, a ręczna
  zmiana stanu jest nieweryfikowalna z samego pliku. Margines względem limitu 1 USD jest duży
  (górna granica ≈ 0.27), więc to kwestia dokumentacji, nie ryzyka.
- Poprawka: dopisać `reconciled_by`/`evidence` do wpisu albo opisać w README, że `unbilled` to
  decyzja ręczna.

## Obszary sprawdzone bez ustaleń
- **Budżet (R-15):** `reserve()` zapisuje wpis `reserved` i robi `fsync` pliku i katalogu przed
  POST (`complete()` wywołuje `reserve` przed `httpx`). Brak retry i brak drugiego żądania przy
  jakimkolwiek niepewnym wyniku: HTTP, timeout, brak `usage.cost` zostawiają wpis `reserved`,
  a kolejne `reserve()` jest blokowane („unsettled reservation”). `flock` blokuje równoległe
  procesy, a niepusty ledger blokuje replay (`stopped_existing_ledger`) i nie nadpisuje raportu.
  Rezerwa z bajtów żądania + 1024 jest konserwatywna (realnie 0.0063–0.009 USD na żądanie
  wobec średniego kosztu 0.0016), więc 160 żądań mieści się w 0.94 USD z zapasem.
  Faktyczny koszt 0.2578 USD, w limicie.
- **Klucz i PII w błędach/logach:** `OpenRouterError` zawiera tylko stały tekst, kod HTTP i tagi
  z allowlisty; `from None` ucina łańcuch wyjątków. Klucz to `SecretStr` i nie trafia do `repr`.
  `turns.py` zmienia `logger.exception` na `logger.warning` bez tracebacku. Stary
  `logger.exception("knowledge search failed")` (`turns.py:106`) jest sprzed zmiany i nie dotyczy
  klasyfikatora.
- **Prompt injection:** wypowiedź idzie jako rola `user`, wynik to wymuszony tool, a trasa i
  jedyne zapytanie do wiedzy wynikają z lokalnych map (`ROUTES`, `safe_query` z allowlisty
  slotów). Model nie zwraca trasy, `confirmation_id` ani `card_ref`. `extra="forbid"`, `strict`,
  duplikaty kluczy JSON (`unique_object`), NaN/inf, `bool` jako confidence, jedna funkcja
  `classify_intents`: wszystko odrzucone testami. Co najwyżej injection zmieni intencję, co jest
  ograniczone do `unclear`/`out_of_scope` lub błędnej, ale nadal lokalnie routowanej intencji.
- **Testy nie mogą wykonać prawdziwego żądania:** `conftest.py` (autouse) podmienia
  `httpx.HTTPTransport.handle_request`, a `datasets/tests/test_evaluate.py` ma własny guard.
  Test CLI uruchamia subprocess w `tmp_path` z pustym `OPENROUTER_API_KEY` i bez `BOT_CORE_*`,
  więc subprocess nie dziedziczy klucza (guard w procesie go nie obejmuje, ale pusty klucz tak).
  Ryzyko resztkowe: guard łata tylko `HTTPTransport`. Klient z `AsyncHTTPTransport` lub inną
  biblioteką ominąłby go, ale kod używa wyłącznie synchronicznego `httpx.Client`.
- **Metryki eval:** błędy i brakujące wiersze zostają w mianownikach. Macierz ma jawną kolumnę
  `__error_or_multi__` i zerowe komórki. Porównanie zbiorów ignoruje kolejność. Slot exact match
  wymaga równości `dict` (`None` z błędu nie równa się `{}`).
- **Zgodność z D-90, D-27, ADR §5:** wiele intencji daje listę bez priorytetów i pytanie „Od czego
  chcesz zacząć?”, także dla `thanks`+`goodbye`, bez kończenia rozmowy. Model nie zmienia
  klienta ani modelu (stała `MODEL`, brak fallbacku: `allow_fallbacks: False`). Klasyfikacja
  i filler mieszczą się w jednym budżecie czasu pierwszego zdania (`turns.py`).
- **Zbędna złożoność:** brak. Wybór surowego `httpx` zamiast SDK zgodny z MIG-05.
  Mały zapach: `Classification` ma teraz 5 nowych pól z domyślnymi wartościami stubowymi, a
  SSE `final` dostał 3 addytywne pola. To zgodne z design.md i opisane w `api-reference.md`.

## Podsumowanie dla autora
Przed merge: REV-01 (poprawka albo jawne `Skip` właściciela z triggerem ponownej oceny) i REV-02
(degradacja zamiast odrzucenia całości). REV-03 i REV-04 zapisać w review-decisions.md z
decyzją. REV-05 do REV-07 mogą iść jako follow-up. Każde ustalenie wymaga wpisu w
`review-decisions.md` przed aktualizacją Kanbana.
