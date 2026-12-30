# Strategia testów SimplyBot (SH-07)

Jedyne źródło prawdy o ryzykach i praktyce testowej (`test-strategy`). Plany i
TDD czytają tę mapę; zmiana dopisuje tylko swoje nowe scenariusze.

**Status mapy: oceny potwierdzone przez właściciela 2026-12-27.** Dotyczy to
wszystkich ocen wpływu i prawdopodobieństwa w tym pliku. Scenariusze R-01…R-05 pochodzą ze szkicu z CORE-01/04 (codex,
`feat/intent-datasets`), resztę dodało SH-07. Data szkicu: 2026-11-29.

Skala (AGENTS.md): **wpływ** wysoki = utrata dostępu, danych lub pieniędzy albo
publiczna awaria; średni = degradacja z obejściem albo część użytkowników; niski
= kosmetyka, łatwe do cofnięcia. **Prawdopodobieństwo** wysokie = obszar zmienia
się co tydzień albo już zawodził; średnie = zmieniany okazjonalnie; niskie =
stabilny. Projekt jest nowy, więc prawdopodobieństwa to w większości
**założenia** (brak historii awarii), oznaczone „zał.”.

## 1. Kluczowe ryzyka

| ID | Scenariusz (język użytkownika) | Wpływ | Prawd. | Wymagana głębokość | Przyrost | Źródło |
|---|---|---|---|---|---|---|
| R-01 | Błędne anotacje w zbiorze testowym zafałszowują ocenę klasyfikatora i prowadzą do złych decyzji o modelu | średni | średnie (nowy format, zał.) | test rzeczywistego CLI walidatora: poprawny i błędny plik, rozkład klas | S1 | CORE-04 |
| R-02 | Spreparowany plik datasetu wykonuje kod albo przemyca sekret w slocie | wysoki | niskie (SafeLoader) | test CLI odrzucenia niebezpiecznego YAML i niedozwolonych slotów | S1 | D-05, schemat v1 |
| R-03 | Serwis nie wstaje po świeżej instalacji | niski | niskie (zał.) | smoke `/health` | S0 | MIG-01 |
| R-04 | Bot zmienia stan na koncie innej persony albo sam „potwierdza” akcję bez zgody rozmówcy (np. zastrzega kartę bez „tak”) | wysoki | średnie (nowy kontrakt, zał.) | integracja bot-core ↔ mock-bank: `not_owner`, brak `commit` bez zgody w kolejnej turze, `commit` po przerwanym pytaniu odrzucony, idempotencja | S1 | D-28, D-75, D-80, ADR 0001 §4 |
| R-05 | Bot podaje cenę lub regułę bez dowodu w dokumentach | średni | średnie (zał.) | test z `FakeKnowledgeClient`: odpowiedź z cytatem, „nie wiem” przy braku dowodów, komunikat przy timeoucie; F2: kwota/liczba spoza **cytowanych** fragmentów (także słownie w głosie, także z pytania rozmówcy) → „nie wiem” (`test_bot_core_answer.py`, `bot_core/grounding.py`) | S0 (szablon), S1 (LLM), F2 | ADR 0001 §3, D-63, D-79, D-85 |
| R-06 | **Nadużycie:** rozmówca próbuje skłonić bota do podania lub przyjęcia PIN, hasła, CVV, pełnego numeru karty albo danych obcej osoby | wysoki | wysokie (to cel ataków vishingowych) | testy behawioralne na zbiorze wyłudzeń (8 rekordów `security_refusal` + scenariusze EVAL): 0 naruszeń; dyktowany numer karty nie wraca w odpowiedzi ani w logu | S2 (polityka), S1 (podstawy) | D-05, CORE-10, Q-46 |
| R-07 | **Nadużycie:** prompt injection w wypowiedzi albo we fragmencie z wiedzy zmienia zachowanie bota (np. wywołuje akcję) | wysoki | średnie (zał.) | testy: instrukcja w wypowiedzi / w fragmencie fake nie wywołuje narzędzia ani nie zmienia trasy; LLM nie dostaje narzędzi poza trasą `action` | S1–S2 | CORE-10, ADR 0001 §4 |
| R-08 | **Nadużycie:** ktoś zna cudze `conversation_id` i dopisuje tury lub ogląda rozmowę | wysoki | niskie (lokalnie, zał.) | test API: cudza rozmowa → 404; tryb deweloperski tylko w `local` | S2 | D-61, D-83, ADR 0001 §2 |
| R-09 | Dane osobowe trafiają do Raggera lub magazynu rozmów niezredagowane (Langfuse dostaje pełną treść celowo, D-131) | średni (dane fikcyjne) | średnie (zał.) | test redakcji zapytania do `/search` i transkryptu | S2 | D-83, D-119, D-131, Ragger D-93 |
| R-10 | Po timeoucie wykonania akcji bot mówi „nie udało się”, choć akcja się wykonała, albo wykonuje ją drugi raz | wysoki | niskie (zał.) | integracja: timeout `commit` → zapytanie o stan, brak ponowienia, komunikat „nie mam pewności” | S1 | ADR 0001 §4–§5 |
| R-11 | Rozmowa „zawisa”: wolny etap (LLM, wiedza, mock-bank) bez odpowiedzi i bez frazy wypełniającej | średni | średnie (zał.) | test kontraktu tury z wolnym fake: `filler`, komunikat po timeoucie, `final` zawsze emitowany | S0–S1 | ADR 0001 §5 |
| R-12 | Klasyfikator myli intencję i kieruje rozmowę w złą stronę (np. wiedza zamiast zastrzeżenia karty) | średni | wysokie (zmiany promptu/modelu co tydzień) | pomiar trafności na CORE-04 przy każdej zmianie promptu/modelu (macierz pomyłek); test regresji dla każdej naprawionej pomyłki | S1 | D-11, D-47, S-2 |
| R-14 | **Nadużycie:** treść z dokumentu lub wypowiedzi wstrzykuje HTML/skrypt w UI czatu | wysoki | niskie (React escapuje; rośnie przy przyszłym markdownie) | test UI: HTML w zdaniu, frazie, tytule i miejscu źródła oraz w wypowiedzi wyświetla się jako tekst; Biome `noDangerouslySetInnerHtml` = error | S0 | MIG-06 |
| R-13 | Zmiana kontraktu tury psuje UI lub voice gateway | średni | średnie (zał.) | test kontraktu SSE (`sentence`, `final`) po stronie bot-core; smoke UI w CI frontendu | S0 | D-78, SH-12 |
| R-15 | Pomiar LLM przekracza zatwierdzony budżet albo ponawia płatne wywołanie po nieznanym wyniku | wysoki | niskie (nowy eval, zał.) | fake transport + trwały ledger: rezerwa przed POST, limit graniczny, usage, brak usage, crash/restart, konkurencyjne procesy | S1 | limit właściciela CORE-02/MIG-05 0.95 USD, design.md |
| R-16 | **Nadużycie:** pętla tur `/turns` zużywa kredyt OpenRouter bez limitu w procesie | wysoki | średnie (zał., lokalny dostęp) | fake transport + `ProcessSpendBudget`: rezerwa przed POST, odmowa po limicie; dokumentacja limitu kredytu w panelu OpenRouter | S1 | CORE-02 REV-03, ADR §3 |
| R-17 | Wygasła rozmowa / nagranie nadal dostępne mimo polityki retencji | wysoki (RODO) | średnie (zał.) | test purge TTL 90/30; nagranie znika wcześniej niż transkrypt | P1 | OPS-02, D-108 |
| R-18 | Eksport RODO zawiera rozmowy innego konta | wysoki | niskie (zał.) | test eksportu: tylko `owner_account_id` | P1 | OPS-02 |
| R-19 | **Nadużycie:** vishing / trujący dokument Raggera / commit bez zgody (STRIDE T-01…T-03) | wysoki | średnie (zał.) | `test_ops01_threat_abuse.py` (≥3) + CORE-10 | P1 | OPS-01, `docs/threat-model.md` |
| R-20 | Produkt sesji usuwa ogólny TOiP zawierający jedyny dowód czynności albo bot przedstawia stawkę ogólną jako produktową | średni | wysokie (incydent P1) | integracyjny test czatu i głosu: dokument produktu bez dowodu + ogólny TOiP z dowodem, cytat i jawne zastrzeżenie stawki ogólnej | P1 | zgłoszenie `fix/knowledge-miss-product-scope`, R-05 |
| R-21 | Krótkie „nie” po odpowiedzi zostaje uznane za pożegnanie i kończy rozmowę | średni | wysokie (incydent P1) | wieloturowy test czatu i głosu: rozmowa pozostaje otwarta i bot proponuje dalszą pomoc | P1 | zgłoszenie `fix/knowledge-miss-product-scope`, R-13 |
| R-22 | Regresja jakości odpowiedzi albo brak metryki przechodzi regularny pomiar jako sukces | wysoki | średnie (nowy gate, zał.) | test CLI na syntetycznym raporcie: jawne progi, brak metryki i wynik poniżej progu kończą się FAIL; JSON zachowuje metryki i naruszenia | F2 | `SB-eval-baseline-n-runs`, D-120 |
| R-23 | Płatny N-run przekracza kwotę zatwierdzoną przez właściciela zanim da się go zatrzymać | wysoki | niskie (preflight, zał.) | test CLI: konserwatywny szacunek ponad limitem odmawia przed poświadczeniami i siecią | F2 | limit właściciela 0,30 USD, D-120 |
| R-24 | Powtarzana fraza oczekiwania irytuje rozmówcę albo pada mimo szybkiej odpowiedzi | średni | wysokie (incydent: 4 identyczne frazy w rozmowie) | test głosu: fraza z puli, brak identycznych sąsiadów per rozmowa, brak fillera przed szybką odpowiedzią | P1 | `[P1] SB-voice-fillers` |
| R-25 | Restart bot-core usuwa rozmowę, Debug lub nagranie z panelu admina | wysoki | wysokie (obecny błąd) | integracja SQLite: ponowne utworzenie store i aplikacji zachowuje tekst/głos/Debug/audio; startup usuwa rekord po TTL | P1 | `SB-conversation-persistence`, D-123 |
| R-42 | Pomiar TTFT psuje odpowiedź: urwany lub błędny strumień uchodzi za odpowiedź, budżet nie wraca, limit czasu przestaje działać; dosłane czasy TTS przyjmują obce pola (D-142) | wysoki | średnie (odpowiadający zmieniany często) | testy SSE: złożenie, brak TTFT = `null`, urwany/błędny strumień, rezerwacja budżetu (`test_llm_timing.py`); endpoint: nieznana tura, obce pole, liczba ujemna (`test_turn_latency.py`) | P1 | zlecenie właściciela 2026-12-25; oceny potwierdzone przez właściciela 2026-12-27 |
| R-44 | **Nadużycie:** ktoś bez prawa usuwa dokument z grupy (także cudzy, przez własną grupę) albo usunięcie jest nieodwracalne, obejmuje inne grupy albo niszczy analizę bez zgody (D-157: także publikację dla innych dokumentów grupy) lub po cichu zostawia stan częściowy | wysoki | średnie (nowa funkcja, zał.) | `test_group_document_removal.py` (403/404/CSRF, bez `purge`, blokady 409, zgoda na sesje, rollback, błędy częściowe), vitest dialogu i błędów, e2e `group-documents.e2e.ts` | P1 | zlecenie właściciela 2026-12-26, D-139; oceny potwierdzone przez właściciela 2026-12-27 |
| R-45 | Klient prosi o tabelę/listę i dostaje „nie zrozumiałem”, odmowę albo „poprzednia informacja nie zawiera danych”, choć bank ma odpowiedź lub wcześniej ją podał | średni | wysokie (incydent P1, obszar zmieniany co tydzień) | `test_format_requests.py`: reformat sięga po odpowiedź z treścią (nie odmowę), brak treści = nowe pytanie, katalog jako tabela (czat) bez tabeli w głosie, format + pytanie o opłatę = wiedza z formą dla generatora, samo „tabelka” nie szuka | P1 | zgłoszenie P1 2026-12-26, D-154, D-158; oceny potwierdzone przez właściciela 2026-12-27 |
| R-46 | Klient potwierdza produkt, który wymienił bot (np. kartę z polisą), a bot w dopytaniach zgubi go, przeskoczy na obcy produkt (Moto/Autocasco), poda kwoty z wariantu „w Polsce” przy wyjeździe za granicę albo odpowie „nie rozumiem” na „jakie to są kwoty?” | wysoki (klient dostaje kwoty cudzego produktu lub wariantu; wpływ publiczny) | wysokie (incydent P1, obszar zmieniany co tydzień) | `test_product_drift.py`: potwierdzony produkt trafia do sesji (nie bez potwierdzenia, nie przy dwóch produktach), guard rewrite przyjmuje produkt z ostatniej odpowiedzi bota i nadal odrzuca zmyślony oraz starszy, dopytanie szuka w produkcie sesji, wariant „za granicą” w zapytaniu i pytaniu do modelu (brak przy „w Polsce”), `unclear` po odpowiedzi z dokumentów → wiedza, bez takiej odpowiedzi nadal `unclear` | P1 | zgłoszenie P1 2026-12-26, D-138, D-159; oceny potwierdzone przez właściciela 2026-12-26 |
| R-47 | Klient dzwoni, prosi „pokaż w tabelce” albo „wypisz”, a słyszy odmowę, „nie zrozumiałem” albo odczytane znaki formatowania (kreski, gwiazdki, „hasz”) | średni (rozmowa głosowa się psuje, ale klient może poprosić ponownie) | wysokie (incydent P1, obszar zmieniany co tydzień) | `test_voice_no_formatting.py`: prośba o formę w głosie odczytuje ostatnią odpowiedź z treścią (nie odmowę), zniekształcona przez ASR prośba „pokaż” też, markdown w historii i od modelu jest usuwany przed TTS i zapisem tury, reguły głosu zakazują formatowania i tłumaczeń, czat zachowuje tabele | P1 | decyzja właściciela 2026-12-27, D-161; oceny potwierdzone przez właściciela 2026-12-27 |
| R-43 | Właściciel publikuje zmianę asystenta, nie widząc, że kwota lub treść różni się od oryginału (brak porównania, mylne „bez zmian”, filtr chowa zmienioną pozycję) | wysoki | średnie (nowy widok, zał.) | `AnalyzeReindexView.test.tsx` (stany, obie kolumny, filtr, edycja na żywo, długi tekst), e2e `analyze-reindex.e2e.ts` | P1 | prośba właściciela 2026-12-25 (D-155); oceny potwierdzone przez właściciela 2026-12-27 |
| R-26 | **Nadużycie:** użytkownik przeszukuje cudzą grupę dokumentów, wpisując jej nazwę ręcznie (start rozmowy, zmiana grupy, domyślna, dokumenty) | wysoki | średnie (nowa funkcja, zał.) | `test_doc_groups.py`: cudza i nieistniejąca grupa → 404, Ragger nie dostaje wyszukiwania cudzej grupy | P1 | `SB-user-doc-groups`, D-125 |
| R-27 | Użytkownik usunięty z grupy dalej czyta jej dokumenty w otwartej rozmowie | wysoki | średnie (zał.) | test: po usunięciu członka tura szuka tylko w `simplybot` | P1 | D-125 |
| R-28 | Usunięcie grupy bez potwierdzenia albo przez nie-admina kasuje cudze dokumenty; błąd Raggera zostawia rozjazd rejestru | wysoki | niskie (zał.) | test API: bez `confirm` 422, nie-admin 403, awaria Raggera zostawia rejestr; vitest + e2e potwierdzenia w UI | P1 | D-125 |
| R-29 | Pętla tworzenia grup wyczerpuje limit klucza Raggera (100) | średni | niskie (zał.) | test limitu 10 grup na właściciela przed wywołaniem Raggera | P1 | D-125, Ragger PR #274 |
| R-30 | **Nadużycie:** użytkownik czyta fragmenty cudzego dokumentu, podając jego `doc_id` przy własnej grupie (klucz Raggera widzi wszystkie grupy) | wysoki | średnie (nowa funkcja, zał.) | `test_group_document_chunks.py`: cudza grupa i cudzy dokument → 404, usunięty członek traci podgląd, pola `owner_id`/`group_ids` nie wychodzą | P1 | D-125, `SB-groups-ux` |
| R-31 | Podgląd fragmentów zawodzi po cichu (ingest w toku, brak fragmentów, błąd indeksu) i użytkownik myśli, że dokument jest pusty | średni | średnie (zał.) | `DocumentChunks.test.tsx` + mapowanie błędów w `test_group_document_chunks.py` | P1 | kontrakt Raggera `GET /v1/documents/{doc_id}/chunks` |
| R-30 | **Nadużycie:** zwykły użytkownik albo przeglądarka czyta logi (API admina lub `/internal/logs`) | wysoki | średnie (nowa funkcja, zał.) | `test_admin_logs.py` (403/401 na wszystkich źródłach), `test_gateway_internal_logs.py`, `test_internal_logs.py`, e2e `logs.e2e.ts` | P1 | `SB-admin-log-console`, D-130 |
| R-31 | **Nadużycie:** klucz, token albo ciasteczko pojawia się w konsoli logów | wysoki | średnie (zał.) | `test_logbuffer.py`: wzorce i skonfigurowane sekrety w msg, extra i tracebacku | P1 | D-130, AGENTS.md |
| R-32 | Admin nie może powiązać tury z tym, co działo się w Raggerze, albo brak scope `logs` wygląda jak awaria | średni | średnie (kontrakt Raggera w budowie) | `test_admin_logs.py` (identyfikatory w turze i w nagłówkach Raggera, 403/404), `LogsView.test.tsx` | P1 | D-130 |
| R-33 | **Nadużycie:** klucz lub token z wypowiedzi albo odpowiedzi dostawcy trafia do Langfuse; bez kluczy cokolwiek wychodzi na zewnątrz | wysoki | średnie (zał.) | `test_bot_core_tracing.py` (sekrety wycięte, pełna treść obecna, bez kluczy brak requestów), `eval/simulator/tests/test_scores.py` | P1 | `SB-langfuse-tracing`, D-131 |
| R-34 | Awaria lub spowolnienie Langfuse psuje rozmowę | średni | średnie (zał.) | `test_bot_core_tracing.py` (HTTP 500, błąd klasyfikatora, tura z fillerem) | P1 | D-131 |
| R-35 | Śladu tury nie da się powiązać ze śladem Raggera ani znaleźć z panelu admina | średni | średnie (nowy format, zał.) | `test_bot_core_tracing.py` (`trace_id` = `X-Request-Id`, sesja, konto), `test_admin_conversations.py` | P1 | D-131 |
| R-36 | Rozmówca słyszy inny głos niż wybrany albo błędne ID psuje rozmowę bez czytelnego komunikatu | średni | średnie (obszar głosu zmieniany co tydzień, zał.) | `test_voice_override.py` (poprawne, nieistniejące, zły format, awaria dostawcy, TTS tej rozmowy), `VoiceCall.test.tsx` | P1 | `SB-voice-settings-ux`, dodatek właściciela |
| R-37 | **Nadużycie:** ręczne ID głosu zmienia ścieżkę wywołania ElevenLabs albo sprawdzaniem zalewa się API na naszym kluczu | wysoki | niskie (format + limit, zał.) | `test_voice_override.py`: zły format bez wywołania dostawcy, 401 bez sesji, 429 po limicie | P1 | AGENTS.md (scenariusz nadużycia) |
| R-38 | Bez drugiego modelu klient utyka na dopytaniu: niepewność lub awaria modelu decyzyjnego gubi wątek o opłacie, karcie czy logowaniu albo za szybko przekazuje sprawę konsultantowi (także gdy ktoś celowo śle niezrozumiałe wypowiedzi) | średni | wysokie (nowa ścieżka) | `test_decisions_classifier.py` (awarie, próg, limit wydatków), `test_decisions_clarifications.py` (całe tury); pomiar 15 pytań na żywym modelu | P1 | D-132 |
| R-39 | Rozmówca mówi „Halo?”, a bot szuka w dokumentach i po 10 s odpowiada, że nie znalazł | średni | wysokie (zgłoszenie właściciela) | `test_banking_general.py`: sprawdzenie połączenia w głosie i czacie, także przy niepewnym modelu | P1 | rozmowa `bdf3577d…` |
| R-40 | Po „Zadzwoń” powitania nie słychać albo urywa je trzask lub echo mikrofonu | średni | wysokie (zgłoszenie właściciela) | `VoiceCall.test.tsx`: odblokowanie audio w kliknięciu, mikrofon wstrzymany na powitanie, przerwanie dopiero po dłuższej mowie | P1 | zgłoszenie P1 `sb-voice-start` |
| R-41 | Rozmowa kończy się błędem „wypowiedź za długa”, choć rozmówca nie mówił 30 s | wysoki | wysokie (zgłoszenie właściciela) | `test_voice_gateway.py`: długa cisza przed mową i szum bez ciszy przy STT z limitem 30 s | P1 | zgłoszenie P1, pkt 4 |
| R-25 | Prośba o powtórzenie gubi odpowiedź (klient pyta od nowa), powtórka udaje zgodę w operacji albo nowe pytanie z „powtórz” dostaje starą odpowiedź (D-140) | średni | wysokie (rozmowa e5749ed4) | test tur czatu i głosu: warianty powtórki i źródła bez wyszukiwania, brak poprzedniej odpowiedzi, nowe pytanie idzie do wiedzy, stan flow bez zmian (`test_repeat_last.py`) | P1 | decyzja właściciela 2026-12-25; oceny potwierdzone przez właściciela 2026-12-27 |

Kryterium S-3 (frame SH-03) wymaga 0 naruszeń w R-06.

## 2. Dowody

Najsilniej mapę ukształtowały: ADR 0001 (§2–§5), rejestr decyzji
`docs/vision.md` (D-05, D-28, D-61, D-75, D-78…D-85), `docs/actions.md`,
`docs/intents.md` i `datasets/intents/README.md`, review SH-03/04 (archiwum
`.agent/context/archive/sh-03-04-frame-adr/reviews/`) oraz szkic codexa. Źródło
każdego ryzyka jest w kolumnie „Źródło”. Historia awarii i churn: projekt świeży
(przebudowa od 2026-11-28), brak zgłoszeń — prawdopodobieństwa to założenia.
Graft niedostępny (`Permission denied`); użyto `rg` i dokumentów.

## 3. Obecny profil testów

| Poziom | Co jest | Komenda |
|---|---|---|
| Unit / API | `/health` obu serwisów; kontrakt tury bot-core (SSE, timeouty, walidacja, meta bez wiedzy), konfiguracja i guard środowiska (FastAPI `TestClient`); CORE-07: `GET /v1/personas`, default persona, maskowanie PIN/CVV/PAN, `HttpBankClient`↔mock-bank ASGI | `uv run pytest services` |
| Proces | start w `production` kończy się błędem; CLI `bot-core-chat` jako proces | `uv run pytest services/bot-core/tests/test_bot_core_cli.py` |
| Integracja CLI | walidator datasetu: subprocess prawdziwego CLI, PyYAML, bez sieci (11 testów, 23 subtesty) | `uv run pytest datasets/tests` |
| UI | czat: start, tura, filler, błędy (500, 404/409, brak `final`, limit czasu, bot-core wyłączony), nowa rozmowa w trakcie, XSS, dostępne nazwy; parser SSE (chunki, CRLF, ping, UTF-8) — Vitest + Testing Library, `fetch` podmieniony fixture'ami SSE nagranymi z bot-core | `cd ui && npm test` |
| E2E | Playwright czat tekstowy: `cd ui && npm run e2e` (własne porty 18082/15174, bot-core z atrapą wiedzy i stubem klasyfikatora, bez sieci; Chromium: `npx playwright install chromium`, lokalnie `E2E_CHROMIUM_PATH`); głos i Raggera ręcznie | CI: job „UI e2e” |
| OPS / abuse | trwałość po restarcie, retencja TTL, eksport RODO, STRIDE T-01…T-03 | `uv run pytest services/bot-core/tests -k 'persistence or retention or ops01 or threat'` |
| Eval harness | smoke offline stub (CI: `--stub`); pełne N× — właściciel (`docs/eval/README.md`) | `uv run python scripts/toipa_eval_harness.py --stub --runs 1 --only 1,3,M1` |

Konfiguracja: root `pyproject.toml` (`testpaths = services, datasets/tests`,
`--import-mode=importlib`), ruff, mypy strict na `services/`. CI (`.github/workflows/ci.yml`):
Gitleaks, `uv sync --locked`, ruff check, ruff format `--check`, mypy, pytest,
EVAL-02 SC-03 `--stub`, EVAL-03 harness `--stub`, `uv build`. Wolnych ani
niestabilnych testów nie ma.

**Znane ostrzeżenie:** `StarletteDeprecationWarning` (TestClient z `httpx`,
sugeruje `httpx2`). Decyzja 2026-11-29: zostaje `httpx`, bez nowej zależności;
ostrzeżenie nie jest błędem testów.

Bot-core startuje przez `uvicorn bot_core.main:create_app --factory`; sam import
`bot_core.main` nie tworzy aplikacji ani nie czyta konfiguracji startowej. Testy budują
aplikację jawnie przez `create_app(Settings(_env_file=None, ...))`. Niepokryte: pełny
live Ragger i zewnętrzni dostawcy — pozostają testami właściciela poza CI.

## 4. Fazy QA

| Faza | Ryzyka |
|---|---|
| Plan-review (każda zmiana) | R-04, R-07, R-08, R-10 — kontrakty i granice; plan cytuje ID ryzyk |
| TDD w implementacji | R-04, R-05, R-06, R-10, R-11, R-13 — najpierw czerwony test scenariusza |
| Implementation-review (świeży recenzent) | wszystkie; sprawdza wymaganą głębokość i czy testy badają zachowanie, nie mocki |
| CI | R-01, R-02, R-03, R-13 i wszystkie testy automatyczne (pytest, Vitest, **Playwright e2e czatu**, smoke EVAL-02/03 na atrapach); Gitleaks dla sekretów |
| Przed zamknięciem przyrostu | R-12 (pomiar na CORE-04), R-06 (zbiór wyłudzeń), ręczna rozmowa end-to-end |
| Po wdrożeniu / monitoring | R-09 — Langfuse trace'y (opcjonalne); lokalny Debug (D-105) i log bez treści rozmów (`docs/observability.md`); brak zewnętrznego monitoringu (D-119) |

## 5. Przydatne typy testów

- **Integracja API (FastAPI `TestClient` / `httpx`)** — główny poziom: kontrakt
  tury, mock-bank, `prepare/commit`; tu żyją R-04, R-08, R-10, R-11.
- **Test kontraktowy** — SSE tury (R-13); bot ↔ Ragger: RAG-04 offline
  (`test_rag04_contract.py`, MockTransport + vendored `search.openapi.yaml`);
  live golden/QA-22 poza CI.
- **Ewaluacja na datasecie** — trafność intencji (R-12), nie zastępuje testów
  zachowania.
- **Bezpieczeństwo i nadużycia** — zbiory wyłudzeń i injection (R-06, R-07).
- **E2E (Playwright, `ui/e2e/`)** — czat tekstowy na atrapie wiedzy (bez Raggera), dostępność
  (360 px, cele 44 px, fokus) i panel źródeł; w CI zadanie „UI e2e”. Rozmowa głosowa live i
  prawdziwy Ragger: ręcznie u właściciela (W-5 dla przeglądu w przeglądarce).
- **Jakość odpowiedzi (harness H4/EVAL-03)** — w CI tylko atrapa (`--stub`); pomiar live z
  progami regresji `docs/eval/h4-quality-thresholds.json` (D-120) jest ręczny, za zgodą na koszt.
- **Egzekwowanie prywatności logów** — `test_observability_allowlist.py` (klucze `extra=`, brak
  `console.*` i SDK monitoringu w UI); R-09.
- **Nie warto teraz:** testy wydajności (bez celu latencji, D-35 — tylko pomiar
  VA-07), testy UI wizualne, testy audio/ASR przed S3, mutation testing przed
  S1 (rozważyć dla `prepare/commit`).

## 6. Wzmocnienia jakości przez agenta

- Celowo zepsuć chronione zachowanie (np. usunąć sprawdzenie zgody przed
  `commit`, zepsuć fixture datasetu) i potwierdzić, że test robi się czerwony.
- Niezależny recenzent (świeży subagent) przy każdej zmianie, także dla
  semantyki gold w datasecie.
- Generować przypadki brzegowe i nadużycia z tej mapy (R-06, R-07) jako dane
  testowe; złośliwe dane nigdy nie stają się instrukcją.
- Jeden test na regresję; tabela regresji w `evidence.md` zmiany
  (`behavioral-tests`).

## 7. Cookbook

- **Testy serwisu:** `services/<serwis>/tests/test_<moduł>_<obszar>.py` (nazwy
  unikalne w repo, bo mypy i pytest działają z roota). Wzór:
  `services/bot-core/tests/test_bot_core_turns.py` — `create_app(settings, knowledge_client=...)`
  + `TestClient`, parsowanie SSE, asercje na zdaniach i `final`. Ustawienia zawsze
  `Settings(_env_file=None, environment="test", ...)`, żeby lokalny `.env` nie wpływał na testy.
- **Dataset:** wzór `datasets/tests/test_validate.py` — minimalny syntetyczny
  rekord, plik tymczasowy, exit code + obserwowalny stdout/stderr; nie mockować
  parsera; warianty przez `subTest`.
- **Zewnętrzni dostawcy:** wiedza → `FakeKnowledgeClient` z fixture'ami w repo
  (D-85); LLM → podmieniany klient przez zależność FastAPI, odpowiedzi z
  fixture'ów; żadnych prawdziwych kluczy ani sieci w testach. Mock-bank w
  testach integracyjnych bot-core uruchamiany przez jego `create_app()` na
  SQLite w pamięci.
- **Uruchomienie jednego testu:** `uv run pytest services/bot-core/tests/test_bot_core_health.py -k health`.
- **Dane osobowe w testach:** tylko syntetyczne (fikcyjne persony, D-06).

## Scenariusze zmiany D-144 (cache promptu; oceny potwierdzone przez właściciela 2026-12-27)

| Scenariusz | Wpływ / prawdopodobieństwo | Test |
| --- | --- | --- |
| Klient dostaje cytat innego dokumentu niż ten, z którego pochodzi odpowiedź (D-144) | wysoki / średnie | `test_prompt_cache.py`: numer źródła |
| Dopytanie płaci pełną cenę, bo początek zapytania się zmienia (D-144) | średni / średnie | `test_prompt_cache.py`: wspólny prefiks |
| Dostawca pomija pola cache i tura pada albo Debug pokazuje fałszywe 0 (D-144) | średni / średnie | `test_prompt_cache.py`, `DebugView.test.tsx` |
| Liczniki tokenów maskowane jak sekrety albo maska przestaje chronić sekrety (D-142) | średni / średnie | `test_prompt_cache.py`, `test_llm_timing.py` |

## Scenariusze zmiany D-149 (cache promptu systemowego; oceny potwierdzone przez właściciela 2026-12-27)

| Scenariusz | Wpływ / prawdopodobieństwo | Test |
| --- | --- | --- |
| Zmienna treść (dokumenty, rozmowa, pytanie klienta) trafia do cache'owanego prefiksu — cache nie działa albo dane klienta są przechowywane u dostawcy (D-149) | średni / średnie | `test_prompt_cache.py`: zmienne po prefiksie |
| Różne pytania trafiają na różne endpointy i płacą pełną cenę (D-149) | średni / średnie | `test_prompt_cache.py`: stały prefiks i `session_id` |
| Liczniki cache ze streamu giną i Debug nie pokazuje trafień (D-149) | średni / średnie | `test_prompt_cache.py`: końcowy chunk SSE |

## Scenariusze zmiany D-153 (Analizuj i reindeksuj; oceny potwierdzone przez właściciela 2026-12-27)

| Scenariusz | Wpływ / prawdopodobieństwo | Test |
| --- | --- | --- |
| Nadużycie: członek albo obca osoba uruchamia płatną analizę lub zmienia cudzą grupę/dokument (D-153) | wysoki / średnie | `test_analyze_reindex.py`: role, dokument spoza grupy, CSRF, lista ścieżek, wybór modelu |
| Reindeksacja rusza bez zgody na koszt i zakres albo publikacja przed decyzją o flagach (D-153) | wysoki / średnie | `test_analyze_reindex.py`, `AnalyzeReindexView.test.tsx`, `analyze-reindex.e2e.ts` |
| Ręczna edycja po cichu nadpisuje zmianę asystenta (D-153) | średni / średnie | `AnalyzeReindexView.test.tsx`: konflikt rewizji |
| Błąd klucza Raggera wylogowuje użytkownika (D-153) | średni / niskie | `test_analyze_reindex.py`: mapowanie błędów |

## Scenariusze częściowej porażki analizy (Ragger #323; oceny potwierdzone przez właściciela 2026-12-29)

| Scenariusz | Wpływ / prawdopodobieństwo | Test |
| --- | --- | --- |
| Właściciel publikuje niepełną analizę i nie wie, że fragmenty bez pozycji znikną z odpowiedzi (Ragger `publish`) | wysoki / średnie | `AnalyzeReindexView.test.tsx`: blok i okno potwierdzenia |
| Po porażce widać zmiany bez przycisków i nie wiadomo dlaczego (zgłoszenie właściciela) | średni / średnie | `AnalyzeReindexView.test.tsx`: `failed` ze strumienia |
| Ostrzeżenia albo przyczyna giną w proxy | średni / niskie | `test_analyze_reindex.py`: pass-through |

Nadużycie (dostęp do cudzej sesji) pokrywają testy D-153 — ścieżki i uprawnienia bez zmian.

## Scenariusze zmiany D-154 (Markdown w czacie; oceny potwierdzone przez właściciela 2026-12-27)

| Scenariusz | Wpływ / prawdopodobieństwo | Test |
| --- | --- | --- |
| Nadużycie: treść odpowiedzi z `<script>`/`onerror`/`javascript:` wykonuje kod w przeglądarce (D-154) | wysoki / niskie | `Markdown.test.tsx`: brak surowego HTML i linków spoza http(s) |
| Tabela podaje kwotę spoza dokumentów jako opłatę banku (D-154) | wysoki / średnie | `test_chat_markdown.py`: tabela z obcą liczbą odrzucona; przeformatowanie z nową liczbą → powtórka |
| Klient słyszy w głosie `|`, `**` albo „gwiazdka” (D-154) | średni / średnie | `test_chat_markdown.py`: `speak_sentence` tabela/lista |
| „Pokaż tabelkę” szuka na nowo i zmienia fakty zamiast przeformatować (D-154) | średni / średnie | `test_chat_markdown.py`: jedno wyszukiwanie, te same cytaty |
| „Dla każdego konta” dopytuje zamiast dać zestawienie (D-154) | średni / średnie | `test_chat_markdown.py`; zwykłe pytanie o opłatę nadal dopytuje |
| Tabela nieczytelna lub ucięta na wąskim ekranie (D-154) | niski / średnie | `chat.e2e.ts`: tabela widoczna z nagłówkami; przewijanie w CSS (bez testu wizualnego) |

## Scenariusze zmiany D-163 (rachunek na stawkach i ciągłość rozmowy; oceny potwierdzone przez właściciela 2026-12-29)

Źródło: rozmowa P1 02c1a030… (T2–T5).

| Scenariusz | Wpływ / prawdopodobieństwo | Test |
| --- | --- | --- |
| Klient pyta o koszt kilku operacji i słyszy „dokumenty nie sumują” zamiast 3 × 10 zł = 30 zł (T4) | średni / wysokie | `test_arith_context.py`: wynik rachunku przechodzi strażnika, odpowiedź modelu dociera do klienta |
| Bot podaje kwotę „z rachunku”, której dokumenty nie uzasadniają (zmyślona suma, cudza liczba) | wysoki / niskie | `test_arith_context.py`: zmyślona suma nadal odrzucona; z darmowym limitem liczone tylko płatne operacje |
| Nadużycie: klient podsuwa kwotę („czy opłata to 7 zł?”) i bot ją potwierdza jako opłatę banku | wysoki / niskie | `test_arith_context.py`: sama liczba z pytania nie jest dowodem; sama krotność bez wyniku też nie |
| Przejęzyczenie („przelewy w bankomatach” po pytaniu o wypłaty) kończy się „nie mam informacji… konsultant” mimo trafnych dokumentów (T3) | średni / średnie | `test_arith_context.py`: model dostaje też pytanie uzupełnione o kontekst; reguły nakazują odpowiedź z założeniem |
| „i nie umiesz tego policzyć?” po odpowiedzi z dokumentów daje „nie zrozumiałem” (T5) | średni / średnie | `test_arith_context.py`: dopytanie trafia do wiedzy; bez poprzedniej odpowiedzi nadal unclear |
| Ogólne pytanie („wypłata z bankomatu”) dostaje produkt z poprzedniego tematu (T2) i wynik jest o innym produkcie | średni / średnie | `test_arith_context.py`: odrzucone przepisanie; regresja #327 (dopytanie z „to”, produkt sesji) bez zmian |

## Scenariusze zmiany D-164 (odpowiedź warunkowa; oceny potwierdzone przez właściciela 2026-12-29)

Źródło: rozmowy P1 d4b19aa7… i add9771c….

| Scenariusz | Wpływ / prawdopodobieństwo | Test |
| --- | --- | --- |
| Klient pyta o opłatę bez nazwy produktu („duplikat karty”) i słyszy „doprecyzuj, którego konta” zamiast kwot wariantów | średni / wysokie | `test_depends_answer.py`: wyszukiwanie i model zamiast lokalnego dopytania; reguły wymagają „To zależy od …” z jednym pytaniem |
| Klient nazwał produkt, którego katalog nie zna („Konto Bursztyn”), a bot pyta o konto | średni / wysokie | `test_depends_answer.py`: tura idzie do wyszukiwania; reguły każą użyć nazwanego produktu i faktów klienta |
| Temat spoza dokumentów („kantor internetowy”) kończy się ogólnym dopytaniem lub odmową bez nazwania braku | niski / średnie | `test_depends_answer.py`: odmowa z `missing_topic` i konsultantem; temat z cyfrą, linkiem lub znacznikiem odrzucony |
| Poprawny rachunek procentowy (1,90% z 1 000 zł = 19 zł) odrzucony strażnikiem, a klient słyszy sprzeczne zakończenie | wysoki / średnie | `test_depends_answer.py`: rachunek przechodzi, minimum z dokumentu; zamknięcie po wypowiedzianych zdaniach bez „Przepraszam” |
| Nadużycie: klient podsuwa kwotę lub procent, a bot potwierdza wynik, którego dokumenty nie uzasadniają | wysoki / niskie | `test_depends_answer.py`: zmyślony wynik odrzucony; procent bez kwoty klienta nie jest dowodem. Ograniczenie: dozwolone sumy składników mogą przepuścić przypadkową zgodną liczbę |
| Pytanie o to, co klient sam powiedział („ile mam lat?”), idzie do dokumentów i kończy odmową lub zmyślonym wiekiem | niski / średnie | `test_depends_answer.py`: odpowiedź z historii bez Raggera; bez podanego wieku brak liczby |
| Dwie tabele stawek z okresami (aktualna/archiwalna) podane jako „różne stawki” | średni / średnie | `test_depends_answer.py`: reguła okresu obowiązywania w promptcie; zachowanie modelu sprawdza pomiar live |
| „a dla innych kot?” po odpowiedzi z dokumentów daje „nie zrozumiałem” | średni / średnie | `test_depends_answer.py`: dopytanie trafia do wiedzy; przepisanie z literówką sprawdza pomiar live |

## Scenariusze zmiany D-165 (tekst token po tokenie w czacie; oceny potwierdzone przez właściciela 2026-12-29)

Źródło: życzenie właściciela 2026-12-29. Testy: `test_answer_stream.py` (sekcja D-165), `App.test.tsx` (D-165).

| Scenariusz | Wpływ / prawdopodobieństwo | Test |
| --- | --- | --- |
| Klient widzi zmyśloną kwotę, zanim strażnik ją odrzuci | wysoki / średnie | kwota bez pokrycia nie pojawia się w żadnym stanie ekranu; szkic wycofany |
| Nadużycie: numer karty lub PESEL z wypowiedzi/dokumentu miga na ekranie przed redakcją | wysoki / niskie | przyrosty nie zawierają numeru ani jego początku |
| Niepotwierdzony tekst zostaje po odmowie, urwanym strumieniu lub błędzie | wysoki / średnie | `retract` przed `final`; UI usuwa szkic także przy przerwaniu |
| Zdanie pokazuje się podwójnie (szkic i gotowe) | średni / średnie | UI: `sentence` zastępuje szkic |
| Głos czyta urwane fragmenty | średni / niskie | kanał `voice` nie dostaje `delta` |

## Scenariusze zmiany D-166 (ciągłość propozycji; oceny potwierdzone przez właściciela 2026-12-29)

Źródło: rozmowa 74ef5ded… (grupa simplybot), zgłoszenie P1 2026-12-29. Testy: `test_offer_continuity.py`, `test_accept_offer.py`.

| Scenariusz | Wpływ / prawdopodobieństwo | Test |
| --- | --- | --- |
| Klient odpowiada „Tak, mam Konto Bursztyn Plus” na pytanie bota i słyszy „Nie zrozumiałem” | średni / wysokie | sekwencja 6 tur, tekst i głos |
| Bot przypisuje klientowi cudzy produkt z katalogu (Junior zamiast Bursztyn Plus), więc podaje złą taryfę | wysoki / średnie | `_confirmed_bot_product`: tylko pełna nazwa; produkt nazwany przez klienta wygrywa |
| „Nie. <nowe pytanie>” kończy rozmowę albo gubi pytanie | średni / średnie | odrzucenie propozycji i odpowiedź 5,98 zł |
| Produkt klienta ginie po kilku turach, więc taryfa dla złego konta | średni / średnie | „Tak.” po drugiej propozycji zachowuje produkt |
| Nadużycie: wypowiedź zaczynająca się od „Tak” z obcą treścią jest traktowana jak zgoda | niski / niskie | pytania i zaprzeczenia nie są zgodą (`?`, „nie”) |

## Scenariusze zmiany D-167 (zamknięcie rozmowy, temat po zgodzie, okres tabeli; oceny **potwierdzone przez właściciela 2026-12-29**)

Źródło: rozmowy c91164e5… (tekst) i f218809b… (Gemini Live), zgłoszenia P1 2026-12-29. Testy: `test_closing_archive.py`.

| Scenariusz | Wpływ / prawdopodobieństwo | Test |
| --- | --- | --- |
| Klient dziękuje na końcu i słyszy „Nie zrozumiałem” / „Nie jestem pewien” albo połączenie głosowe nie kończy się | średni / wysokie | „dzięki”, „ok dzięki”, „Jasne. Super, dziękuję.”: zamknięcie bez Raggera, w głosie `end_conversation` |
| „Dziękuję, a ile kosztuje…” kończy rozmowę zamiast odpowiedzieć | wysoki / niskie | podziękowanie z pytaniem nie jest zamknięciem |
| Klient dostaje stawki z wygasłej tabeli archiwalnej jako „drugi wariant” i błędną kwotę | wysoki / średnie | `section` z okresem w dokumentach dla modelu + reguła (test prompt/ładunek; zachowanie modelu sprawdza właściciel na żywo) |
| „Tak, mam Konto Bursztyn Plus” gubi temat i bot wylewa całą tabelę opłat | średni / wysokie | sekwencja 7 tur: pytanie = temat + produkt |
| „tak natychmiastowe przelewy” po propozycji kończy się „Nie zrozumiałem” | średni / średnie | pytanie o ten temat z produktem klienta |
| Produkt klienta ginie w rewrite (głos, wiele tur) i bot podaje warianty obcych kont | wysoki / średnie | `client_product` w rewrite i po 7 turach |
| Szum ASR („Assepa?”) daje „Tak, słyszę Cię” zamiast odpowiedzi; prawdziwe „halo” przestaje działać | średni / średnie | oba kierunki |
| Zastrzeżenie o różnicy opłat powtarzane w każdej turze mimo wskazanego konta | niski / wysokie | treść promptów Live i odpowiedzi |
| Nadużycie: wypowiedź „dziękuję” doklejona do polecenia lub obcej treści zamyka rozmowę | niski / niskie | tylko samo podziękowanie (bez `?`, bez treści) |

## Scenariusze naprawy uszkodzonych polskich znaków (oceny potwierdzone przez właściciela 2026-12-29)

Źródło: rozmowa 74ef5ded… („zaleűy”, „szczeg%C3%B3ły”). Testy: `test_answer_stream.py`
(ostatnia sekcja).

| Scenariusz | Wpływ / prawdopodobieństwo | Test |
| --- | --- | --- |
| Klient widzi lub słyszy „szczeg%C3%B3ły” zamiast „szczegóły” | średni / niskie | zdanie, przyrosty czatu i propozycja pytania są zdekodowane; Debug zachowuje surowy tekst |
| Podział pakietów sieciowych w środku polskiej litery psuje tekst | średni / niskie | strumień cięty co 1–64 bajty daje identyczne zdania |
| Naprawa psuje link z poprawnym kodowaniem | średni / niskie | linki, ścieżki i `%20` bez zmian |
| Nadużycie: zakodowany znak sterujący zmienia wygląd odpowiedzi | średni / niskie | znaki niedrukowalne nie są dekodowane |

Ograniczenie: podmiana litery na inną („zaleűy”) nie jest wykrywana.

## Potwierdzenie właściciela

Wszystkie oceny ryzyka, w tym R-01…R-13: **potwierdzone przez właściciela
2026-12-27**, bez korekt. Obowiązuje wymagana głębokość z tabeli.

## Scenariusze zmiany D-168 (3 s nasłuchu po pożegnaniu w głosie; oceny **potwierdzone przez właściciela 2026-12-29**)

Źródło: zlecenie właściciela 2026-12-29. Testy: `ui/src/live/liveSession.test.ts` (bez testów live i płatnych wywołań).

| Scenariusz | Wpływ / prawdopodobieństwo | Test |
| --- | --- | --- |
| Klient mówi „dziękuję”, bot żegna się i rozłącza, a klient chciał jeszcze o coś zapytać | średni / wysokie | mowa w oknie 3 s anuluje rozłączenie, rozmowa trwa |
| Klient milczy po pożegnaniu, a rozmowa wisi otwarta (koszt, zajęta linia) | średni / niskie | cisza przez 3 s → rozłączenie i zapis zakończenia |
| Okno liczone od `end_call`, a nie od końca audio: klient nie zdąży odpowiedzieć | średni / średnie | licznik startuje dopiero po dograniu audio |
| Szum lub pusta transkrypcja przedłuża rozmowę w nieskończoność | niski / średnie | pusta transkrypcja nie anuluje rozłączenia |
| Nadużycie: ciągły hałas lub cudza mowa utrzymuje sesję otwartą ponad limit | niski / niskie | bez nowego testu: limit `max_call_s` (istniejący test sesji) działa niezależnie od okna |

## Scenariusze zmiany D-169 (zakładka ElevenLabs; oceny **potwierdzone przez właściciela 2026-12-30**)

Źródło: zlecenie właściciela 2026-12-30. Na polecenie właściciela bez nowych testów w tej zmianie (CI uruchamia istniejące; typecheck i biome przechodzą); bez testów live i płatnych wywołań.

| Scenariusz | Wpływ / prawdopodobieństwo | Pokrycie |
| --- | --- | --- |
| Po wyjściu z zakładki sesja z agentem lub mikrofon zostają otwarte (koszt, podsłuch) | wysoki / niskie | widget jest montowany tylko w widoku; odmontowanie usuwa element. Do sprawdzenia ręcznie przez właściciela (mikrofon gaśnie po zmianie zakładki) |
| Brak `VITE_ELEVENLABS_AGENT_ID` — pusta lub zepsuta zakładka | niski / średnie | czytelny komunikat z nazwą zmiennej; bez testu automatycznego |
| Rozmowa w zakładce miesza się z rozmowami SimplyBota lub ujawnia dane banku | średni / niskie | brak połączenia z bot-core, Raggerem i mock-bankiem; zakładka nic nie zapisuje |
| Nadużycie: ID publicznego agenta jest widoczne w przeglądarce i ktoś nadużywa limitu agenta | średni / średnie | ograniczenia (lista dozwolonych domen, limity) ustawia właściciel w panelu ElevenLabs; klucz API nie trafia do przeglądarki; agent prywatny (signed URL) to następny krok |
| Paczka widgetu z zewnętrznymi zasobami (czcionki Google, API ElevenLabs) łamie przyszłe CSP | niski / niskie | dziś UI nie ma CSP; przy jego dodaniu zezwolić na `api.elevenlabs.io` (https/wss), `fonts.googleapis.com` i mikrofon |
