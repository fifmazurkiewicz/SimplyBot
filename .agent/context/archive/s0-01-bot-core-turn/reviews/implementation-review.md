# Implementation review — s0-01-bot-core-turn

- **Recenzent:** świeży, niezależny subagent (`implementation-review`), 2026-11-29. Kodu nie edytował.
- **Baza / zakres:** HEAD `28b5411` na `rebuild/bank-voicebot`; zmiany niezacommitowane:
  `pyproject.toml`, `uv.lock`, `services/bot-core/**` (nowe: `config.py`, `classifier.py`,
  `knowledge.py`, `responder.py`, `conversations.py`, `turns.py`, `cli.py`, `routers/`,
  `fixtures/knowledge.json`, 3 pliki testów; zmieniony `main.py`, `pyproject.toml`),
  `docs/api-reference.md`, `docs/installation.md`, `docs/testing-strategy.md`.
- **Przeczytane:** `AGENTS.md`, skille `implementation-review` i `review-decisions`, `frame.md`,
  `research.md`, `decisions.md`, `plan.md` (z „Uzupełnienia po plan-review”), `progress.md`,
  `evidence.md`, `reviews/plan-review.md`, ADR 0001 §1–§6 i Konsekwencje, `docs/testing-strategy.md`,
  `docs/api-reference.md`, `docs/installation.md`, `.env.example`, cały diff i nowe pliki.
- **Graft:** serwer MCP niedostępny (connection closed); użyto `grep`/odczytu plików.

## Wynik: **REVISE**

Implementacja jest mała, czytelna i w większości wiernie realizuje kontrakt z ADR §2/§3/§5 oraz
uzupełnienia po plan-review. Wszystkie checki są zielone, a ręczny przebieg przez uvicorn i curl
zgadza się z `api-reference.md`. Do poprawy przed commitem zostają dwie wady asynchroniczne/kontraktowe
średniej wagi (REV-001, REV-002), obie potwierdzone eksperymentem, oraz kilka drobnych. Wszystkie mają
dyspozycję „Proposed: Fix now” w `review-decisions.md` i są otwarte.

## Ustalenia

### Średnie

**REV-001 — Wyszukiwanie wiedzy działa dalej po rozłączeniu klienta (wyciek zadania).**
`services/bot-core/src/bot_core/turns.py:47-56`. `asyncio.ensure_future(...)` tworzy osobne zadanie.
Gdy generator `run_turn` zostanie zamknięty lub anulowany, np. przy rozłączeniu klienta SSE, a od S3
także przy barge-in w voice gateway, zadanie `work` nie jest anulowane. Działa wtedy do
`timeout_knowledge_s`, a wynik przepada.
*Dowód:* skrypt w scratchpadzie (`leak.py`): `run_turn` z wolnym klientem, odebrany `filler`, potem
`aclose()`. Po zamknięciu `{'started': 1, 'cancelled': 0}`, a po 1,2 s `{'finished': 1}`. Wyszukiwanie
nie zostało anulowane.
*Wpływ:* w S0 ograniczony (fake, 3 s). W S4 każde przerwanie zostawi osierocone żądanie HTTP do
Raggera. Narusza to oczekiwanie „brak wycieku zadań”.
*Poprawka:* objąć część od `ensure_future` do końca obsługi `try/finally: if not work.done(): work.cancel()`.
Alternatywa: `asyncio.timeout()` bez osobnego zadania, z fillerem przez `asyncio.wait`. Test
behawioralny: wolny klient wiedzy, odebrać pierwsze zdarzenie, zamknąć generator i sprawdzić, że
wyszukiwanie otrzymało anulowanie.

**REV-002 — Nieoczekiwany wyjątek w turze daje 200 z pustym strumieniem, bez `final`.**
`services/bot-core/src/bot_core/turns.py:38-67`. Ochronę ma tylko wywołanie `knowledge.search`.
Wyjątek z `classifier.classify`, z `responder.from_knowledge` (poza `try` w `_answer_from_knowledge`)
albo z `responder.meta` przerywa strumień po wysłaniu nagłówków 200.
*Dowód:* `midstream.py`: klasyfikator rzucający `ValueError`, `TestClient` → `status 200`,
`text/event-stream`, body `''`. Nie ma `final` ani komunikatu.
*Wpływ:* łamie regułę „`final` dokładnie raz, zawsze” (R-11, R-13, plan „Kontrakt”), którą odziedziczą
UI i voice gateway. Rozmowa w głosie milknie. W S1 klasyfikator LLM (CORE-02) uczyni ten scenariusz
realnym.
*Poprawka:* w `run_turn` złapać `Exception` wokół klasyfikacji i budowy odpowiedzi. Zalogować tylko
etap i typ błędu (`logger.exception("turn failed", extra={"stage": ...})`, bez tekstu), użyć
`responder.technical_problem()`, a `final` wysłać z `intent="unclassified"`/`route="knowledge"` (albo
jawną wartością zapisaną w api-reference). Test: klasyfikator rzucający wyjątek → strumień zawiera
zdanie o problemie technicznym i dokładnie jeden `final`.

### Niskie

**REV-003 — Nieużywany zapis transkryptu w pamięci (YAGNI, ograniczenie celu danych).**
`conversations.py:12-24` (`Turn`, `Conversation.turns`), `turns.py:41,59`. Lista `turns` jest tylko
zapisywana, nic jej nie czyta. Trzyma surowy tekst użytkownika bez redakcji PII i rośnie bez limitu
w każdej z 1000 rozmów. To dane osobowe zbierane bez celu (AGENTS.md, RODO) i nieograniczona pamięć.
*Poprawka:* usunąć `Turn` i `turns`. Historia wraca z CORE-12 (S2) razem z redakcją PII.

**REV-004 — Stub klasyfikatora połyka krótkie pytania i dopasowuje fragmenty słów.**
`classifier.py:38-44`. Dopasowanie `phrase in rest` działa na podciągach i dopuszcza jedno dowolne
słowo resztki. *Dowód (CLI):* „Cześć, karta?” → powitanie meta, bez wyszukiwania; „Halogeny” →
powitanie („halo” w „halogeny”).
*Poprawka:* dopasowywać całe słowa (`re.search(rf"\b{phrase}\b", ...)`). Trasę `meta` wybierać tylko
wtedy, gdy resztka jest pusta albo należy do małej listy grzecznościowej (np. „bardzo”). Dodać jeden
test: powitanie z jednym słowem merytorycznym trafia do trasy `knowledge`.

**REV-005 — Testy i CLI zależą od lokalnego `.env` i środowiska; import CLI buduje aplikację.**
- `test_bot_core_cli.py:15` (`main()` woła `Settings()` z env i `.env`) oraz
  `test_bot_core_cli.py:34`, `test_bot_core_settings.py:24` (subprocess dziedziczy `os.environ` i
  katalog repo, więc czyta `.env`). To łamie regułę z `testing-strategy.md` („Ustawienia zawsze
  `_env_file=None`”).
- `cli.py:12` importuje `bot_core.main`, który przy imporcie wykonuje `app = create_app()`. CLI buduje
  więc całą aplikację FastAPI tylko po to, żeby dostać `check_startup`. Lokalny `.env` z
  `BOT_CORE_ENVIRONMENT=production` wywraca przy tym zbieranie testów.
*Poprawka:* przenieść `check_startup` do `config.py` (CLI nie importuje `main`). W testach CLI
przekazać `Settings(_env_file=None, environment="test")` przez parametr `main(settings=...)` albo
`monkeypatch.chdir(tmp_path)` i ustawić env. W subprocessach podać `cwd=tmp_path` i env bez kluczy
`BOT_CORE_*` poza ustawianym. Na Linuksie w CI testy są stabilne, bo nie ma tam `.env`; problem
dotyczy maszyn deweloperów.

**REV-006 — Rozjazdy w dokumentacji względem uzgodnień z plan-review.**
- `.env.example:7` i `docs/installation.md:51`: „tryb deweloperski tylko w `local`”, a kod i
  `api-reference.md:5` dopuszczają `local`/`test` (PR-06b: opisać `test` jako tryb wyłącznie dla testów).
- `docs/api-reference.md:35`: brak adnotacji, że `intent` w S0 jest tymczasowy i UI może opierać logikę
  tylko na `route`/`end_conversation` (PR-03).
- `docs/api-reference.md`: usunięto odnośnik do `legacy/` (PR-17 kazał go zostawić).
- Brak zdania „Sentry: brak do S2 — luka gotowości produkcyjnej” w installation/development (PR-15).
  `installation.md:59` mówi tylko, że klucze dochodzą w S2.
- Kwoty w fixture'ze są cyframi („3 procent”, „10 złotych”), a ADR §2 wymaga formy do odczytu. Plan nie
  zapisał odroczenia normalizacji do CORE-08 (PR-11).
- `installation.md:53`: `BOT_CORE_TIMEOUT_*` sugeruje, że S0 używa wszystkich timeoutów, a
  `TIMEOUT_CLASSIFY_S`/`TIMEOUT_TOOL_S` są ignorowane (`extra="ignore"`). Wystarczy dopisek „S0 używa:
  KNOWLEDGE, FIRST_SENTENCE, FILLER_AFTER”.
*Poprawka:* poprawić te zdania. Bez zmian w kodzie.

**REV-007 — Ścieżka timeoutu pierwszego zdania nie ma testu; ustawienia dopuszczają sprzeczny budżet.**
`turns.py:51-56`, `config.py:18-20`. Gałąź `technical_problem()` po `timeout_first_sentence_s` nie ma
testu. Przy domyślnych wartościach (wiedza 3 s < pierwsze zdanie 4 s) jest nieosiągalna, ale wejdzie
w użycie w S1 (`generate`). `filler_after_s ≥ timeout_first_sentence_s` daje `remaining = 0`, czyli
filler i od razu „problem techniczny”.
*Poprawka:* test z `timeout_knowledge_s=1.0`, `timeout_first_sentence_s=0.2` → `filler`, zdanie
„problem techniczny”, dokładnie jeden `final`, czas < 1 s. Opcjonalnie `model_validator` w `Settings`:
`filler_after_s < timeout_first_sentence_s`.

### Informacyjne (bez rekordu decyzji)
- `fastapi.sse` wysyła komentarz `: ping` po 15 s bezczynności. Budżet 4 s go nie wywoła, ale
  api-reference może dodać zdanie „klient ignoruje linie komentarza `:`”. `data:` ma JSON z `\uXXXX`
  (`ensure_ascii`). Jest poprawny, czytelność curl gorsza.
- Odpowiedź 422 Pydantic odsyła `input`, czyli cały tekst wypowiedzi. Nie trafia do logów (access log
  ma tylko ścieżkę i status), tylko do klienta. Zostaje bez zmian.
- `logger.exception` przy awarii wiedzy loguje komunikat wyjątku klienta. Dla fake'a jest bezpieczny.
  Przy `HttpKnowledgeClient` (S4) trzeba sprawdzić, że komunikaty nie niosą zapytania.
- Równoległe tury w jednej rozmowie i `ended` ustawiane po zdaniach (rozłączenie po pożegnaniu
  zostawia rozmowę otwartą) zostają świadomie poza S0 (plan-review PR-08).
- Limit 1000 rozmów nie ma testu. Scenariusz nadużycia ma wpływ niski, więc wg mapy ryzyk wystarcza
  istniejące pokrycie lub smoke.
- `routers/` dla jednego routera jest opcjonalne (plan-review YAGNI), nie blokuje.
- Plan-review sugerował drugie celowe zepsucie (wiedza w trasie `meta` → T-5 czerwony). `evidence.md`
  go nie ma; to nie wymóg.

## Zgodność z ADR i api-reference

| Punkt | Stan |
|---|---|
| §2 `POST /v1/conversations` `{channel, persona_id?, profile_id?}` → 201 `{conversation_id, greeting}`, 422 dla złego kanału | OK (test + curl) |
| §2 tura `{text, asr_confidence?}`, 404/409/422 przed strumieniem | OK (curl: 409, 404, 422) |
| §2 zdarzenia `sentence`/`filler`/`final`, klucze `final` | OK na ścieżkach szczęśliwych i awarii wiedzy; **`final` nie jest gwarantowany przy innym wyjątku (REV-002)** |
| §2 bez markdown; kwoty w formie do odczytu | markdown OK; kwoty cyframi, odroczenie niezapisane (REV-006) |
| §3 port `search(query, *, groups, top_k, trace_id)`, `SearchResult`/`Hit` z ADR, `groups=["simplybot"]` | OK |
| §3 `meta` bez wiedzy (D-84), jedna próba bez retry, `no_evidence` → konsultant | OK (T-5, T-12, T-3) |
| §3 `unavailable` → „nie mogę teraz tego sprawdzić” | OK (T-4, T-11) |
| §5 filler od przyjęcia tury, wiedza od startu etapu, pierwsze zdanie od przyjęcia tury | OK semantycznie; brak anulowania przy rozłączeniu (REV-001); brak testu pierwszego zdania (REV-007) |
| Konsekwencje: tryb deweloperski, 127.0.0.1 | guard `production` OK (uvicorn exit 1, CLI exit 1); domyślny host uvicorna to 127.0.0.1; docs OK |
| Telemetria | `telemetry={"auto_configure": False}` jest nakładane po wartości z env (`fastapi/applications.py:1011-1022`), więc jawna wartość wygrywa |

## Pokrycie planu

| Krok / test | Stan |
|---|---|
| P-1 pydantic-settings 2.16.3, plugin mypy | Done |
| P-2/P-3 moduły i testy T-1…T-17 | obecne. T-1–T-6, T-9 (`/health` w istniejącym teście), T-10–T-17 pokryte; T-8/T-17 CLI w procesie i jako proces |
| P-4 checki | zielone (niżej) |
| P-5 docs | zrobione, z rozjazdami REV-006 |
| P-6 review → commit → push → CI | trwa. **CI nieuruchomione**: brak commita i pusha, brak numeru runu (luka weryfikacji) |
| P-7 roadmapa | Planned |

## Dowody testów (uruchomione przez recenzenta, macOS arm64)

| Komenda | Wynik |
|---|---|
| `uv sync --locked` | OK |
| `uv run ruff check .` | All checks passed |
| `uv run ruff format --check .` | 76 files already formatted |
| `uv run mypy` | Success, 19 plików |
| `uv run pytest -q` | 35 passed, 23 subtests, 1 ostrzeżenie (`StarletteDeprecationWarning`, znane) w 4,3 s |
| uvicorn `127.0.0.1:18731` + curl | strumień zgodny z api-reference (wiedza z cytatem, `no_evidence` + konsultant, pożegnanie `meta`/`end_conversation: true`), potem 409, 404 i 422 dla 2001 znaków; proces zatrzymany |
| `BOT_CORE_ENVIRONMENT=production` uvicorn / `bot-core-chat` | exit 1 / exit 1, komunikat bez sekretów |
| `leak.py` (scratchpad) | potwierdza REV-001 |
| `midstream.py` (scratchpad) | potwierdza REV-002 |
| CLI: „Cześć, karta?”, „Halogeny” | potwierdza REV-004 |

Nie uruchomiono: `uv build --all-packages` (wynik w `evidence.md` od autora), Gitleaks (tylko CI),
CI na Linuksie (brak pusha).

**Jakość testów.** Testy badają obserwowalne zachowanie: HTTP, surowy strumień SSE, stdout i kod
wyjścia procesu. Spy na kliencie wiedzy jest uzasadniony granicą D-84 i regułą „jedna próba”. Testy
procesowe mają timeout 30 s i nie zależą od platformy, więc w CI na Linuksie powinny być stabilne;
lokalną zależność od `.env` opisuje REV-005. Brakuje testów anulowania (REV-001), wyjątku poza wiedzą
(REV-002) i timeoutu pierwszego zdania (REV-007). R-11 (średni/średni) wymaga testu znanej awarii,
a „final zawsze” to część tej awarii.

## Bezpieczeństwo i prywatność
- Logi: tylko etap i rodzaj zdarzenia, bez treści wypowiedzi. Access log uvicorna ma ścieżkę z
  `conversation_id`, bez body.
- Guard `production` i `knowledge_client=http` działa w aplikacji i w CLI.
- `conversation_id` = `uuid4().hex`; limit 1000 rozmów.
- Transkrypt trzymany bez celu (REV-003).
- Nie wykonano telemetrii ani połączeń zewnętrznych. Brak Sentry to znana luka produkcyjna (SH-09, S2),
  w docs niewyrażona wprost (REV-006).
- `.env*` nie były czytane.

## Konwencje
Zgodne z repo: `create_app` + `TestClient`, nazwy testów unikalne, mypy strict, bez nowych
zależności poza pydantic-settings, SSE z wbudowanego FastAPI. Drobne: CLI zależy od `main`
(REV-005).

## Dalej
Wrócić z REV-001…REV-007 do implementacji, potem przejrzeć zaktualizowany diff i dowody, wypchnąć
i sprawdzić `gh run watch`.

## Runda 2

- **Recenzent:** ten sam niezależny subagent, 2026-11-29. Kodu nie edytował.
- **Zakres:** poprawki do REV-001…007 w `turns.py`, `conversations.py`, `classifier.py`, `config.py`,
  `cli.py`, `main.py`, testach i dokumentacji (`.env.example`, `installation.md`,
  `api-reference.md`) oraz wpis w `evidence.md`.

### Weryfikacja ustaleń z rundy 1

| ID | Stan | Dowód recenzenta |
|---|---|---|
| REV-001 | **rozwiązane** | `finally` anuluje `work` (`turns.py:64-67`). `GeneratorExit` i `CancelledError` nie są łapane przez `except Exception`, więc trafiają do `finally`. `leak.py` ponownie: `cancelled: 1, finished: 0`, 0 zadań w tle. Test `test_abandoned_turn_stops_the_knowledge_search` bez poprawki byłby czerwony (czeka 1 s na anulowanie), co zgadza się z mutacją w `evidence.md`. |
| REV-002 | **rozwiązane** | `except Exception` → `technical_problem()` + `final` (`turns.py:61-63`). `midstream.py` ponownie: 2× `sentence` „problem techniczny” + `final`. Test `test_unexpected_turn_error_...`. |
| REV-003 | **rozwiązane** | `Turn`/`turns` usunięte; w pamięci zostają tylko metadane rozmowy. |
| REV-004 | **rozwiązane** | dopasowanie po całych słowach (`_remove_phrase`) i resztka tylko z `_POLITE_FILLERS`. Test sprawdza „Halogeny” i „Cześć, karta?” → `knowledge` oraz „Cześć!”, „Dziękuję bardzo”, „Dzień dobry” → `meta`. |
| REV-005 | **rozwiązane** (z resztą informacyjną) | `check_startup` przeniesione do `config.py`, CLI nie importuje `main`. Testy CLI używają `Settings(_env_file=None, environment="test")`, subprocessy `cwd=tmp_path` i env bez `BOT_CORE_*`. |
| REV-006 | **rozwiązane** | `.env.example:7-8` i `installation.md` opisują `local`/`test`. W api-reference są: tymczasowy `intent`, kwoty do odczytu w S1 (CORE-08), luka Sentry, `legacy/`, reguła „nigdy bez `final`”. Timeouty rozdzielone na S0 i S1. |
| REV-007 | **rozwiązane** | test `test_reply_that_misses_first_sentence_budget_...` (wiedza 5 s, budżet 0,3 s → „problem techniczny” + `final`). Walidator `filler_after_s < timeout_first_sentence_s` z testem. `remaining` jest teraz zawsze > 0. |

### Nowe ustalenia

**REV-008 (niska): kształt `final` po błędzie klasyfikacji nie jest opisany.**
`turns.py:21` (`FALLBACK = Classification("unclassified", "meta")`), `docs/api-reference.md:35-40`.
Gdy klasyfikator rzuci wyjątek, `final` ma `intent: "unclassified"` i `route: "meta"`. Api-reference
łączy `unclassified` z trasą `knowledge`, a przy „Nieoczekiwany błąd w turze” nie podaje trasy. UI
i gateway opierają się na `route`, więc kontrakt musi to mówić. Wybór `meta` (bez wiedzy i bez akcji)
jest rozsądny. Błąd po udanej klasyfikacji zachowuje prawdziwą trasę.
*Poprawka:* dopisać jedno zdanie do api-reference. Opcjonalnie dodać asercję `final.route == "meta"`
w `test_unexpected_turn_error_...`.

### Informacyjne (bez rekordu)
- Moduły testów nadal importują `bot_core.main`, a ten przy imporcie wykonuje `app = create_app()`
  z ustawieniami z env i `.env`. Lokalny `.env` z `BOT_CORE_ENVIRONMENT=production` wywróci zbieranie
  testów. W CI nie ma `.env`, więc tam to nie występuje. Pełna poprawka wymaga `uvicorn --factory`
  i zmiany komendy startu; to poza S0.
- `filler` jest emitowany wewnątrz `try`. Wyjątek po fillerze daje filler, potem przeprosiny i `final`,
  co jest zgodne z kontraktem.
- Walidator ustawień przy złych wartościach w env zatrzymuje start z `ValidationError`. To pożądane
  zachowanie (fail fast).
- `collections.abc.AsyncGenerator[TurnEvent]` z jednym parametrem: mypy przechodzi (domyślny
  parametr w typeshed), w czasie wykonania na 3.12 działa.

### Checki (runda 2, uruchomione przez recenzenta)

| Komenda | Wynik |
|---|---|
| `uv run ruff check .` | All checks passed |
| `uv run ruff format --check .` | 78 files already formatted |
| `uv run mypy` | Success, 19 plików |
| `uv run pytest -q` | 40 passed, 23 subtests, 1 znane ostrzeżenie, 3,5 s |
| `leak.py`, `midstream.py` (scratchpad) | REV-001 i REV-002 nie odtwarzają się |

CI nadal nieuruchomione (brak pusha), Gitleaks tylko w CI.

### Wynik rundy 2: **REVISE (drobny)**

REV-001…007 są rozwiązane i nie widzę regresji. Został REV-008: jedno zdanie w dokumentacji, rekord
Fix now jest otwarty. Po jego poprawce wynik to **approve** bez kolejnej pełnej rundy. Potem commit,
push i `gh run watch`.
