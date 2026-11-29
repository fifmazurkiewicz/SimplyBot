# Niezależny implementation-review — CORE-06 (3de8ced)

- **Zakres:** commit `3de8ced` (baza `ce47e97`) na `origin/feat/s1-persona-flow`. Tylko ten commit. CORE-07 jest poprawiane równolegle i nie jest oceniane.
- **Metoda:** `git fetch`, potem `git show` / `git diff` na zdalnym commicie. Bez checkoutu, bez commita, bez pusha.
- **Niezależność:** recenzent to inna sesja AI niż autor. Autor miał własny `implementation-review.md`, więc ten dokument jest drugą, niezależną opinią.
- **Testy:** NIE uruchomiłem ich. Wnioski opieram na czytaniu kodu i testów. Liczby z `evidence.md` (52 passed, ruff, mypy) traktuję jako deklarację autora, nie jako zweryfikowane.
- **Graft:** niedostępny (MCP nie połączył się). Użyłem `git show` i `rg`.
- **Dokumenty odniesienia:** `docs/roadmap.md` CORE-06, `docs/vision.md` D-12, ADR 0001 §4, `docs/actions.md` A-01.

## Werdykt: **REVISE**

Struktura jest dobra:
- Commit jest wywoływany tylko z `_on_confirmation` po `affirm`.
- Stan jest kluczowany po `conversation_id`.
- Bank dodatkowo sprawdza `conversation_id` i `customer_id`.
- `confirmation_id` nie trafia do zdań.

Mimo to są dwa problemy poważne i kilka znaczących:
- Matcher zgody uznaje za „tak" wypowiedzi, które zawierają zaprzeczenie.
- Przepływu nie da się uruchomić z czatu.
- Ścieżka R-10 jest w produkcji prawdopodobnie nieosiągalna.
- Test R-10 nie dowodzi tego, co twierdzi.
- Nie ma ochrony przed wyścigiem tur.

## Ustalenia (od najpoważniejszych)

### REV-01 — blocker — matcher zgody uznaje „tak, ale nie…" za zgodę
- **Plik:** `services/bot-core/src/bot_core/flows/consent.py:60-66`
- **Problem:** po dopasowaniu całej frazy kod przyjmuje, że wypowiedź do 4 słów zaczynająca się od `tak/yes/ok/jasne/pewnie` jest zgodą. Reszta wypowiedzi jest ignorowana.
- **Scenariusz awarii:**
  - Klientka mówi „tak, ale nie teraz", „ok nie rób tego", „tak nie wiem", „jasne że nie" lub „pewnie nie".
  - Matcher zwraca `affirm`, a `_commit_block` wykonuje nieodwracalne, **permanentne** zastrzeżenie karty.
  - To dokładnie ryzyko „commit bez jawnej zgody" z `plan.md` (wpływ wysoki).
  - Testy tego nie łapią: `unclear_consent` sprawdza tylko „może później zobaczymy".
- **Poprawka:**
  - Zgoda tylko przy dokładnym dopasowaniu znormalizowanej całej wypowiedzi do `_AFFIRM`. Usunąć heurystykę „pierwsze słowo".
  - Opcjonalnie dopuścić prefiks + wypełniacze (np. „tak proszę", „tak, zastrzeż") z jawnej listy.
  - Wypowiedź zawierająca jakikolwiek token odmowy lub zaprzeczenia (`nie`, `nigdy`, `anuluj`, `stop`, `czekaj`) nigdy nie jest `affirm`.
  - Dodać testy tabelaryczne: „tak ale nie", „ok nie", „tak nie wiem", „jasne że nie", „tak?", „nie, tak" — każda ma dawać `unclear` lub `refuse`.
- **Uwaga:** „no" jako `refuse` jest bezpieczne, ale po polsku często znaczy „tak" (np. „no dobra"). Wynik tylko upierdliwy, nie niebezpieczny. Do rozważenia jako `unclear`.

### REV-02 — major — flow nie ma wywołującego `start_flow`; roadmapa oznacza go jako Done
- **Pliki:** `flows/engine.py:46`, `turns.py:41-57`, `docs/roadmap.md:81`
- **Problem:**
  - `rg start_flow services/` na commicie daje tylko definicję. W kodzie produkcyjnym nie ma wywołania.
  - Komentarz w `turns.py` mówi „start robi router / start_flow", ale żaden router tego nie robi. Klasyfikator jest `StubClassifier`.
  - `run_turn` tylko *kontynuuje* flow, który nikt nie rozpoczął.
- **Scenariusz awarii:**
  - Użytkownik pisze „zgubiłam kartę". Przechodzi to przez knowledge/stub, a nie przez flow.
  - Zastrzeżenie karty w produkcie nie działa end-to-end, a CORE-06 jest „Done".
  - Test hooka (`test_bot_core_turns.py`, `test_run_turn_continues…`) sam woła `engine.start_flow`, więc maskuje lukę.
- **Poprawka:**
  - Albo dodać minimalne wywołanie `start_flow` po intencji `card_lost_stolen` w `run_turn`, z testem przez `POST /v1/conversations/{id}/turns`.
  - Albo przestawić CORE-06 na „In progress / zakres: silnik" i jawnie zapisać w roadmapie, że start jest w CORE-07.
  - Obecny stan jest niespójny z `plan.md` (Task 3 „hook + wiring").

### REV-03 — major — brak serializacji tur: wyścig „tak" / „tak" i „tak" / „nie"
- **Plik:** `flows/engine.py:213-262`, `flows/store.py`
- **Problem:**
  - `_on_confirmation` czyta `awaiting_confirmation`, potem robi `await` na commit.
  - Stan zmienia się dopiero po odpowiedzi banku. Nie ma fazy `committing` ani blokady na rozmowę.
  - Router nie serializuje tur, bo każdy POST to osobny handler.
- **Scenariusz awarii:**
  - (a) Dwa szybkie „tak" (podwójne kliknięcie, voice + tekst) dają dwa commity. Bank jest idempotentny, więc brak podwójnej mutacji, ale oba żądania zwracają „Zastrzegłam…" i generują podwójny audyt.
  - (b) „tak" i równolegle „nie": jedna tura anuluje i mówi „nie zastrzegam", druga commituje. Użytkownik słyszy, że karta jest wolna, a jest zablokowana.
  - (c) Podobny problem z `start_flow` i `store.clear` w trakcie commita.
- **Poprawka:**
  - Przed pierwszym `await` w `_on_confirmation` atomowo ustawić `state.phase = "committing"`. W jednym wątku asyncio to wystarcza.
  - Dla tur zbieżnych zwracać „przetwarzam". Albo dodać `asyncio.Lock` per `conversation_id`.
  - Dodać test `asyncio.gather(continue_flow("tak"), continue_flow("nie"))` i `("tak","tak")`: dokładnie jeden commit po stronie banku i spójna odpowiedź.

### REV-04 — major — ścieżka R-10 (timeout → GET confirmation) jest w produkcji prawdopodobnie nieosiągalna
- **Pliki:** `flows/engine.py:253-274`, `bank_client/client.py` (`call_tool`/`_parse`), `main.py:25-33`
- **Problem:**
  - Rekoncyliacja odpala się tylko przy `TimeoutError` z `asyncio.wait_for`.
  - `HttpBankClient` ma własny timeout httpx (`timeout_s`) i w `main.py` oba ustawiono na `settings.timeout_tool_s = 2.0`.
  - httpx zgłosi `ReadTimeout`, która zostaje zamieniona na `ToolCallError`. Ten wariant idzie do gałęzi `failed` + „problem techniczny", **bez** GET.
  - To samo dotyczy 5xx, resetu połączenia po wysłaniu żądania i nie-JSON-a: `ToolCallError` w commit oznacza „nie wiem, czy się wykonało".
- **Scenariusz awarii:**
  - Bank wykonał zastrzeżenie, ale odpowiedź się zgubiła lub spóźniła.
  - Bot mówi „problem techniczny, rozmowa z konsultantem", a karta jest zablokowana.
  - Klientka dzwoni ponownie i dostaje `invalid_state`. To dokładnie przypadek, przed którym R-10 i ADR §4 mają chronić.
- **Poprawka:**
  - Każdy błąd transportowy lub timeout w commit (`TimeoutError`, `ToolCallError`) kieruje do jednokrotnego `get_confirmation` (bez ponowienia commita).
  - Albo, jeśli granica jest świadomie szersza: zapewnić `engine_timeout > client_timeout` i traktować oba tak samo.
  - Test przez prawdziwy `HttpBankClient` z transportem, który zawiesza odpowiedź (obsługa httpx `ReadTimeout`), a nie przez opakowanie klienta.

### REV-05 — major — testy nie dowodzą tego, co twierdzą (R-10, idempotencja, TTL po stronie banku)
- **Plik:** `tests/test_flows_block_card.py:310-389, 241-268`
- **Problem:**
  - **R-10:** `_SlowCommitBank` robi `await asyncio.sleep(10)` *przed* wywołaniem banku, a `wait_for` anuluje to po 0,05 s. Commit **nigdy nie dociera** do banku. Asercja „karta nadal active" jest więc trywialna. Test sprawdza tylko ścieżkę „commit nie doszedł, GET → nie committed".
  - Niepokryty jest groźny przypadek: bank wykonał commit, odpowiedź zginęła, GET zwraca `committed`. Gałąź `engine.py:345-355` nie ma testu.
  - **Idempotencja:** `test_commit_idempotent_via_bank` woła bank bezpośrednio dwa razy. To dowodzi mock-banku, nie bot-core. Brak testów: drugie „tak" po `completed`, równoległe „tak", „tak" po wygaśnięciu po stronie banku (`confirmation_expired` z commit, `engine.py:281`).
  - **Not-owner:** `test_not_owner_prepare…` wstrzykuje stan do `store` i wywołuje prywatne `_prepare_block`. To test implementacji. Zabezpieczenia w `engine.py:124` i `139` są tautologiczne, bo `chosen` pochodzi z `state.cards`. Realną ochroną jest bank.
  - **Brak** testu wyścigu (REV-03) i testu przez HTTP/SSE.
- **Poprawka:** dopisać testy wymienione powyżej. W teście R-10 pozwolić bankowi wykonać commit, a odpowiedź „zgubić" po jego stronie (np. opakowanie, które woła bank, a potem śpi). Asercje: GET zwraca `committed`, odpowiedź to „Zastrzegłam…", dokładnie 1 commit.

### REV-06 — minor — prompt zgody oparty o lokalną kartę, nie o `effect` z banku
- **Plik:** `flows/engine.py:204-211`
- **Problem:** `effect` z prepare jest zapisywany, ale niewykorzystywany. Pytanie „Czy mam to zrobić?" renderuje się z lokalnej karty.
- **Scenariusz awarii:** rozjazd (stara lista kart, inny `card_ref`) powoduje, że użytkownik potwierdza coś innego niż to, co zostanie wykonane.
- **Poprawka:** przed pytaniem porównać `effect.card.last4`/`card_type` z wybraną kartą i przy rozbieżności zakończyć błędem. Albo renderować prompt z `effect`.

### REV-07 — minor — zachowanie pętli dopytań i odporność hooka
- **Plik:** `engine.py:234-239`, `turns.py:43-57`
- **Problem:**
  - Brak limitu dopytań „proszę odpowiedzieć tak/nie". Hook jest przed klasyfikatorem, więc „połącz z konsultantem" lub zgłoszenie fraudu w stanie `awaiting_confirmation` jest uwięzione w pętli aż do wygaśnięcia.
  - Wyjątek w `continue_flow` po wysłaniu commita jest połykany i tura idzie normalną ścieżką. Stan zostaje `awaiting_confirmation`, a użytkownik nie dostaje wyniku.
- **Poprawka:** limit prób (np. 2 → anuluj z komunikatem), rozpoznanie odmowy/konsultanta/eskalacji, a w `except` rozstrzygnięcie stanu (np. `failed` + „uncertain").
- **Uwaga:** w pełni ma to sens dopiero z CORE-09.

### REV-08 — minor — higiena i dryf
- **`time.time()` jako zegar TTL:** lepszy `time.monotonic()`. Skok zegara ściennego wydłuża lub skraca okno zgody.
- **Dwa TTL:** TTL lokalny liczony od odpowiedzi prepare jest zawsze ≥ TTL banku, więc po stronie bota nic nie ukróci okna. To dopuszczalne, bo bank rozstrzyga, ale bank-side expiry wymaga testu (REV-05).
- **`FakeBankClient` duplikuje logikę mock-banku** (statusy, kody, idempotencja). Ryzyko dryfu. Fake ignoruje też `conversation_id` w `get_confirmation`. Warto ograniczyć jego użycie lub oprzeć na wspólnym kontrakcie.
- **`FlowStateStore`** nie ma wygaszania. Wpisy żyją do końca procesu (pamięć, brak sprzątania po zakończonej rozmowie).
- **Proces:** `review-decisions.md` i `implementation-review.md` w tym samym commicie opisują „APPROVE" autora. To nie jest niezależna ocena. Dyspozycje REV-01…04 autora dotyczą innych spraw niż powyższe. Po tej recenzji trzeba dodać dyspozycje dla REV-01…08 z tego dokumentu przed zamknięciem.

## Odpowiedzi na pytania z zadania

| Pytanie | Ocena |
|---|---|
| Commit tylko po jawnej zgodzie w tej samej rozmowie? | **Strukturalnie tak** (jedyny caller `_commit_block` po `affirm`, stan per `conversation_id`, bank sprawdza `conversation_id`). **Semantycznie nie** — REV-01 pozwala na „zgodę" w wypowiedziach z zaprzeczeniem. |
| TTL | Lokalnie i w banku działa. Przypadek „po stronie banku wygasło" jest obsłużony w kodzie (`engine.py:281`), ale bez testu (REV-05). |
| Idempotencja | Zapewnia ją bank. Po stronie bota brak zabezpieczenia przed podwójną turą (REV-03), a testy sprawdzają tylko bank (REV-05). |
| Wyścigi | Brak jakiejkolwiek ochrony (REV-03). |
| Maskowanie wyników narzędzi w odpowiedziach | Odpowiedzi budują się wyłącznie z szablonów (`templates.py`): jedynie `last4` i typ karty. `confirmation_id`, `card_ref` i `last_result` nie trafiają do zdań ani do logów. Spełnione przez konstrukcję. Test `no_conf_id_leak` sprawdza dwa zdania, nie wszystkie ścieżki. |

## Pokrycie planu

| Pozycja planu | Status |
|---|---|
| Task 1: definicje + store + silnik | Zrobione. Brak ochrony przed wyścigiem. |
| Task 2: `get_confirmation` + Fake | Zrobione. R-10 w produkcji nieosiągalne (REV-04). |
| Task 3: hook w turns + wiring main | Hook jest. **Start flow z czatu nie jest podłączony** (REV-02). |
| Task 4: testy + evidence + roadmapa | Testy częściowo trywialne (REV-05). Roadmapa „Done" przedwczesna. |

## Zalecana kolejność poprawek
1. REV-01 (matcher zgody) + testy tabelaryczne.
2. REV-03 (faza `committing`) + test współbieżności.
3. REV-04 (rekoncyliacja przy każdym błędzie commita) + test z realnym timeoutem httpx.
4. REV-05 (prawdziwe testy R-10 i wygaśnięcia po stronie banku).
5. REV-02 (podłączyć start flow albo cofnąć status roadmapy).
6. REV-06…08.

Po poprawkach potrzebna ponowna recenzja różnicy. Dyspozycje (`review-decisions.md`) dla każdego ustalenia musi zapisać autor lub właściciel; ten dokument ich nie zapisuje.
