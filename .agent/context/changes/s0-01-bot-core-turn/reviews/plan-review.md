# Plan review — s0-01-bot-core-turn

- **Recenzent:** świeży, niezależny subagent (`plan-review`), 2026-11-29.
- **Przeczytane:** `AGENTS.md`, `frame.md`, `research.md`, `decisions.md`,
  `plan.md`, `progress.md`, ADR 0001 §1–§3, §5, Konsekwencje,
  `docs/testing-strategy.md`, `docs/roadmap.md` (S0), `docs/vision.md`
  D-78…D-85, `docs/intents.md`, `docs/installation.md`, `docs/api-reference.md`,
  `.env.example`, `.github/workflows/ci.yml`, root `pyproject.toml`,
  `services/bot-core/` (obecny kod: tylko `/health`).
- **Graft:** serwer MCP niedostępny (connection closed); użyto `rg`/`grep` i
  dokumentów.
- **Sprawdzone fakty z research:** `fastapi/sse.py` (`EventSourceResponse`,
  `ServerSentEvent`) i `fastapi/telemetry` (`auto_configure`,
  `FASTAPI_OTEL_AUTO_CONFIGURE`) istnieją w `.venv`. P-1 jest już wykonany w
  drzewie roboczym (niezacommitowane): `pydantic-settings 2.16.3`, upload
  2026-11-13, czyli ponad 14 dni karencji.

## Wynik: **REVISE**

Kierunek planu jest dobry: mały zakres, brak nowych zależności poza
pydantic-settings, fake'i przez `Depends`, test-first, celowe zepsucie timeoutu.
Plan nie zamyka jednak **kształtu kontraktu tury na wire**. UI (MIG-06) i voice
gateway (VA-02) odziedziczą to, co powstanie w S0, więc to luka materialna
(R-13). Do tego dochodzą niedookreślone semantyki z ADR (brak dowodów → propozycja
konsultanta, liczenie timeoutów), brak własnych scenariuszy zmiany z oceną
ryzyka i kilka niebezpiecznych domyślnych ustawień. Wszystkie poprawki to
uzupełnienie planu, nie zmiana podejścia. Po ich wpisaniu plan nadaje się do
approve bez ponownego pełnego review: wystarczy sprawdzić diff `plan.md`.

## Ustalenia

| ID | Waga | Miejsce | Ustalenie | Konkretna poprawka |
|---|---|---|---|---|
| PR-01 | **Wysoka** | `plan.md` P-3, T-1; ADR §2 | Plan nie określa ciała `POST /v1/conversations`. ADR §2 wymaga `{channel: "text"\|"voice", persona_id, profile_id}` i kanału stałego dla rozmowy (D-73). Jeśli S0 przyjmie puste ciało, UI zbuduje się na innym kontrakcie. | Dopisać schemat żądania: `channel` (enum, wymagany), `persona_id` i `profile_id` (string, w S0 opcjonalne albo z jawną wartością domyślną, zapisane w rozmowie, bez logiki). Odpowiedź `{conversation_id, greeting}`. T-1 sprawdza też 422 dla złego `channel`. |
| PR-02 | **Wysoka** | `plan.md` P-3, T-2/T-4; ADR §2 | Brak formatu zdarzeń SSE na wire: nazwa `event:`, struktura `data:` (JSON?) dla `sentence`/`filler`, schemat `citations[]`, kolejność zdarzeń, liczba `final`. Bez tego UI i gateway będą zgadywać. | W planie (i w P-5 `api-reference.md`) zapisać: `event: sentence` z `data: {"text": ...}`, `event: filler` z `data: {"text": ...}`, `event: final` z `data: {intent, route, citations: [{doc_id, title, locator}], end_conversation, escalation_reason}` (`escalation_reason` zawsze obecne, `null` gdy brak). Reguły: `final` dokładnie raz i ostatni, najwyżej jeden `filler` przed pierwszym `sentence`. Dodać test kontraktowy (T-10): parsowanie surowego strumienia tekstowego (linie `event:`/`data:`), dokładny zbiór kluczy `final`, `final` ostatni i jedyny. To wymagana głębokość R-13. |
| PR-03 | **Średnia** | `plan.md` P-3; `decisions.md` (stub klasyfikatora); `docs/intents.md` | Nie wiadomo, jakie wartości `intent` wyśle stub. Katalog CORE-01 nie ma intencji meta (powitanie, podziękowanie, pożegnanie), a stub nie rozpozna np. `fees_question`. Ryzyko: UI zacznie polegać na przypadkowych nazwach. | Ustalić jawne wartości S0, np. `greeting`/`thanks`/`goodbye` dla `meta` i `knowledge_unclassified` dla reszty. Zapisać je w `api-reference.md` jako tymczasowe do CORE-02, z adnotacją, że UI nie może na nich opierać logiki (tylko `route` i `end_conversation`). Odnotować brak intencji meta w katalogu jako pytanie do CORE-01/Q-41. |
| PR-04 | **Średnia** | T-3; ADR §3 | ADR §3: przy `no_evidence` bot mówi, że nie ma tej informacji, **i proponuje konsultanta**. T-3 sprawdza tylko „nie mam tej informacji” i brak cytatów. Nie wiadomo też, jaki `route` i `escalation_reason` ma `final`. | T-3: zdanie zawiera propozycję konsultanta, `final.route == "knowledge"`, `citations == []`, `escalation_reason is None` (albo inna jawna decyzja). Analogicznie T-4 dla `unavailable`. |
| PR-05 | **Średnia** | T-4; ADR §5; `.env.example` | Semantyka timeoutów jest niedookreślona: `filler` po 700 ms **od przyjęcia tury** bez pierwszego zdania, `ragger_search` 3 s od startu etapu, `generate` 4 s od przyjęcia tury. T-4 nie mówi, że test podmienia ustawienia na małe wartości. Na domyślnych test trwałby ponad 3 s i byłby niestabilny. Brak też asercji „jedna próba, bez retry” i testu negatywnego „szybka odpowiedź bez `filler`”. | T-4: ustawienia przez override `get_settings` (np. filler 0,05 s, wiedza 0,2 s), fake śpiący dłużej. Asercje: `filler` przed komunikatem „nie mogę teraz tego sprawdzić”, `final` emitowany, czas poniżej np. 1 s, klient wiedzy wołany dokładnie raz. T-2 dopisuje: brak `filler` przy szybkim fake. Dopisać też przypadek wyjątku z klienta wiedzy (fake rzuca) → ta sama ścieżka `unavailable` i `final`, bez 500 w środku strumienia (R-11: „`final` zawsze”). Zapisać, które timeouty S0 faktycznie używa (wiedza, filler, pierwsze zdanie), a które są tylko wczytywane (`CLASSIFY`, `TOOL`), żeby nie budować martwej obsługi. |
| PR-06 | **Średnia** | T-7; `decisions.md` (guard); ADR Konsekwencje; `.env.example` | (a) Nie jest ustalona domyślna wartość `BOT_CORE_ENVIRONMENT`. Domyślne `local` oznacza, że wdrożenie bez zmiennej po cichu działa w trybie deweloperskim. (b) `.env.example` mówi „tryb deweloperski tylko w `local`”, a plan dopuszcza też `test`. (c) ADR wymaga trybu deweloperskiego „nasłuch tylko na 127.0.0.1”; plan tego nie egzekwuje ani nie dokumentuje. (d) „Aplikacja nie startuje” nie ma obserwowalnej definicji, a moduł robi `app = create_app()` przy imporcie. (e) Jeśli Settings czyta `.env`, testy zależą od lokalnego pliku dewelopera. | Zdecydować i zapisać w `decisions.md`: brak domyślnej wartości (wymagana zmienna) **albo** domyślne `local` z uzasadnieniem. `test` dopuszczać tylko dla testów i opisać to w `.env.example`. Docs i CLI uruchamiają uvicorn na `--host 127.0.0.1`; ostrzeżenie w docs, że `0.0.0.0` jest niedozwolone w trybie deweloperskim. T-7: `create_app(settings=...)` rzuca jawny błąd konfiguracji z czytelnym komunikatem; dodatkowo jeden test subprocess (`python -c "import bot_core.main"` z env `production`) kończy się kodem ≠ 0 bez śladu sekretów w stderr. Testy budują Settings z jawnych wartości (`_env_file=None`), bez czytania `.env`. |
| PR-07 | **Średnia** | `plan.md` (sekcja testów); AGENTS.md (risk map) | AGENTS.md wymaga, żeby zmiana zapisała **własne** scenariusze awarii z oceną wpływu i prawdopodobieństwa przy planie. Plan cytuje tylko R-03/R-05/R-11/R-13 i nie ma scenariusza nadużycia z oceną (T-6 jest, ale bez oceny). | Dopisać tabelę 3–4 scenariuszy w języku użytkownika z oceną i źródłem, np.: S0-a „wdrożony serwis działa bez kont w trybie deweloperskim” (wpływ wysoki/średni — dane fikcyjne, ale dostęp do rozmów; prawd. niskie) → T-7; S0-b **nadużycie** „ktoś zalewa serwis długimi wypowiedziami lub tysiącami rozmów i wyczerpuje pamięć” (średni/niskie lokalnie) → T-6 + limit; S0-c „CLI daje inne odpowiedzi niż API” (niski/średnie) → T-8. Oceny do potwierdzenia przez właściciela, jak w mapie. |
| PR-08 | **Średnia** | `decisions.md` (magazyn w pamięci); T-6 | Magazyn w pamięci bez limitów: nieograniczona liczba rozmów i tur (DoS pamięci), `conversation_id` jako jedyna „ochrona” przed S2, utrata stanu przy `--reload` i wielu workerach, wyścigi przy równoległych turach w jednej rozmowie. | `conversation_id` = `uuid4` (nieodgadywalne); niepoprawne lub nieznane id → 404 (T-6). Prosty limit rozmów (np. stała 1000, najstarsza usuwana) albo jawna akceptacja braku limitu z uzasadnieniem „tylko 127.0.0.1”. Docs: jeden worker, `--reload` czyści rozmowy. Poza zakresem (YAGNI): blokady per rozmowa — wystarczy zapis „tury w jednej rozmowie sekwencyjnie po stronie klienta”. |
| PR-09 | **Średnia** | T-8; `decisions.md` (CLI) | CLI „w procesie, bez HTTP” może obejść kontrakt i mieć własną ścieżkę logiki. Plan nie dopisuje `[project.scripts]` (`bot-core-chat`) ani nie mówi, jak test uruchamia CLI. Ryzyko importu `httpx`/`TestClient` (zależność tylko dev) w kodzie runtime. | CLI woła **tę samą** funkcję obsługi tury (generator zdarzeń), z której korzysta router; wypisuje `sentence`/`filler` i cytaty z `final`. Dodać `[project.scripts] bot-core-chat = "bot_core.cli:main"`. T-8 uruchamia prawdziwy proces (`sys.executable -m bot_core.cli`, stdin → stdout, exit 0, pusta linia/EOF kończy), zgodnie z cookbookiem (subprocess, obserwowalny stdout). CLI przechodzi przez ten sam guard środowiska. Bez `httpx` w kodzie runtime. |
| PR-10 | **Średnia** | `decisions.md` (FakeKnowledgeClient: „wspólne słowa”); T-2/T-3 | Dopasowanie po wspólnych słowach jest kruche w polszczyźnie (fleksja: „opłata”/„opłaty”) i daje fałszywe trafienia na słowach funkcyjnych („jak”, „w”, „za”). T-3 może przypadkiem trafić dokument, a T-2 działać tylko na jednym brzmieniu. | Ustalić normalizację (lowercase, usunięcie interpunkcji, lista stop-słów, porównanie prefiksu np. 5 znaków albo słowa kluczowe w fixturze) i próg (min. 1 słowo treściowe → `ok`). Testy dobierają wypowiedzi świadomie: T-2 z odmienioną formą, T-3 bez wspólnych słów treściowych. Fixture zawiera `doc_id`, `title`, `text`, `locator` jak `SearchResult` z ADR §3. |
| PR-11 | **Niska** | T-2; ADR §2 | „Brak markdown” i „kwoty w formie do odczytu” nie mają kryterium. Szablon bierze pierwsze zdanie fixture'u, więc forma kwot zależy od fixture'u. | T-2: zdania nie zawierają `*`, `#`, `` ` ``, `[`, `](`. Fixture pisać kwotami do odczytu („pięć złotych”) albo jawnie odłożyć normalizację kwot do CORE-08 (S1) i zapisać to w planie. |
| PR-12 | **Niska** | T-6 | Granice walidacji niejasne: czy tekst z samych spacji jest „pusty”, dokładna granica 2000 (2000 OK, 2001 → 422), walidacja `asr_confidence?` (ADR §2) w zakresie 0..1. | Dopisać przypadki brzegowe: `"   "` → 422, 2000 znaków → 200, 2001 → 422, `asr_confidence` 1,5 → 422, brak pola → OK. |
| PR-13 | **Niska** | P-3; ADR §1, D-83 | Logowanie nie jest opisane. Redakcja PII przychodzi dopiero w S2, a stub wysyła całą wypowiedź jako `search_query`. | Zapis w planie: w S0 logi tylko metadane techniczne (id rozmowy, trasa, status wiedzy, czasy), **bez** tekstu wypowiedzi i odpowiedzi. Sprawdzenie w implementation-review (bez nowego testu). |
| PR-14 | **Niska** | P-3; ADR Konsekwencje („jedno stałe konto deweloperskie”) | Plan nie zapisuje właściciela rozmowy. CORE-14 będzie musiał zmienić model danych. | Opcjonalnie (tani krok): rekord rozmowy ma pole `account_id = "dev"`. Bez auth i bez nagłówków — tylko pole. Jeśli pominięte, zapisać to jako świadome odroczenie do CORE-14. |
| PR-15 | **Niska** | `decisions.md` (telemetria); AGENTS.md (Sentry) | `auto_configure=False` jest poprawne, ale nie ma dowodu, że jawna wartość wygrywa z `FASTAPI_OTEL_AUTO_CONFIGURE=true`. Sentry jest odłożone do S2, ale brak go jako widocznej luki gotowości produkcyjnej. | Dowód w `evidence.md`: jednorazowa ręczna próba albo mały test z `FASTAPI_OTEL_AUTO_CONFIGURE=true` (aplikacja startuje, brak eksportu i brak błędu o brakującym eksporterze). W `docs/installation.md` albo `development.md` zdanie „Sentry: brak do S2 — luka gotowości produkcyjnej”. |
| PR-16 | **Niska** | P-4, P-6; AGENTS.md (CI, review) | Lokalna weryfikacja pomija kroki CI `uv sync --locked` i `uv build --all-packages`. P-6 nie wskazuje komendy sprawdzenia CI ani nazwy skilla review. P-1 jest oznaczony jako planowany, a jest już wykonany. | P-4: `uv sync --locked && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest && uv build --all-packages --out-dir dist`. P-6: `implementation-review` (świeży subagent), dyspozycje w `reviews/review-decisions.md`, po pushu `gh run watch` i numer runu w `evidence.md`. `progress.md`: P-1 Done (2.16.3, karencja OK). |
| PR-17 | **Niska** | P-5 `docs/api-reference.md` | Strona odsyła do MIG-08 (P1). Usunięcie legacy jest OK, ale trzeba zostawić odnośnik do `legacy/` i zaktualizować tę notkę. Kontrakt powinien wymieniać zdarzenia z PR-02, a nie tylko ścieżki. | Nowa strona: ścieżki, schematy żądań i odpowiedzi, zdarzenia SSE z przykładem `curl -N`, tymczasowe wartości `intent` (PR-03), adnotacja „wewnętrzny, S0, bez auth do CORE-14”. Notka o MIG-08 dotyczy już tylko README/mkdocs. |

## Zgodność z ADR §2 / §3 / §5 — podsumowanie

- **§2 kontrakt tury:** brakuje ciała `POST /v1/conversations` (PR-01),
  formatu zdarzeń (PR-02), `asr_confidence?` (PR-12) i wartości `intent`
  (PR-03). Brak auth jest zgodny z ADR Konsekwencje (tryb deweloperski do
  CORE-14), o ile spełniony jest warunek 127.0.0.1 (PR-06). `/interrupt` jest
  poprawnie poza zakresem (S3).
- **§3 wiedza:** port `KnowledgeClient.search(query, *, groups, top_k, trace_id)`
  i `SearchResult` muszą mieć dokładnie ten kształt (fake to adapter portu).
  Warto to dopisać do P-3, wraz z `groups=["simplybot"]`. Trasa `meta` bez
  wiedzy (T-5) jest OK. Przy `no_evidence` brakuje propozycji konsultanta
  (PR-04). „Jedna próba, bez retry” wymaga asercji (PR-05). Wybór fake/HTTP
  przez `BOT_CORE_KNOWLEDGE_CLIENT` zamiast „brak `RAGGER_BASE_URL`” z §3 jest
  zgodny z SH-10 i D-85 (informacyjne, bez zmiany).
- **§5 latencja:** wartości zgadzają się z `.env.example`. Do dopisania: punkt
  odniesienia liczenia timeoutów i to, które z nich S0 wykonuje (PR-05).

## Głębokość testów względem mapy ryzyk

Oceny w mapie są niepotwierdzone, więc obowiązuje głębokość z tabeli.

| Ryzyko | Wymagane | T-1…T-9 po poprawkach | Stan |
|---|---|---|---|
| R-03 | smoke `/health` | T-9 | OK |
| R-05 | cytat, „nie wiem”, komunikat przy timeoucie | T-2, T-3, T-4 + PR-04, PR-10 | OK po poprawkach |
| R-11 | wolny fake: `filler`, komunikat, `final` zawsze | T-4 + PR-05 (override, wyjątek, jedna próba) | luka bez PR-05 |
| R-13 | test kontraktu SSE (`sentence`, `final`) | T-10 z PR-02 (surowy strumień, dokładne klucze) | **luka** |
| abuse (wejście) | AGENTS.md: min. 1 scenariusz | T-6 + PR-08, PR-12 | OK po poprawkach |
| D-83/D-85 guard | — | T-7 + PR-06 | OK po poprawkach |

Testy na poziomie `TestClient` z parsowaniem SSE badają zachowanie obserwowalne.
Spy na fake w T-5 (brak wywołania wiedzy) jest uzasadniony, bo to granica
kontraktu D-84, a nie szczegół implementacji. Celowe usunięcie timeoutu jako
dowód czerwonego T-4 jest dobre. Warto dodać drugie celowe zepsucie: wołanie
wiedzy w trasie `meta` → T-5 czerwony.

## YAGNI — czego nie robić w S0

- Nie budować `HttpKnowledgeClient` ani jego szkieletu (S4, D-85); `http` →
  tylko błąd konfiguracji.
- Nie implementować obsługi `TIMEOUT_CLASSIFY_S`/`TIMEOUT_TOOL_S` poza
  wczytaniem ustawień (stub jest synchroniczny, narzędzi brak).
- Nie wprowadzać Protocolu ani abstrakcji magazynu rozmów; wystarczy
  klasa/dict za `Depends(get_store)`. Trwałość w S2.
- Nie robić historii rozmowy w odpowiedziach, `/interrupt`, eskalacji, redakcji
  PII, Sentry/Langfuse, auth ani nagłówków sesji.
- Nie dodawać `sse-starlette`, klienta HTTP w CLI ani wyszukiwania wektorowego w
  fake.
- Pakiet `routers/` dla jednego routera jest opcjonalny; plik
  `conversations_api.py` wystarczy (drobne, nie blokuje).
- Diagram Archify: przepływ wewnątrz bot-core nie zmienia granic z ADR i
  diagramów SH-08, więc nowy diagram nie jest wymagany (SH-11 osobno).

## Praca ręczna vs automatyczna i dowody (stan planu)

Plan ma kolumnę „Rodzaj”, komendy i `evidence.md`, czyli minimum jest spełnione.
Po PR-16 oczekiwane dowody z implementacji to:
1. lista czerwonych testów przed implementacją (P-2) z wynikiem `pytest`;
2. pełny przebieg komend z PR-16 na zielono;
3. dwa celowe zepsucia (timeout → T-4 czerwony; wiedza w `meta` → T-5 czerwony);
4. ręcznie (właściciel lub agent): `uvicorn --host 127.0.0.1 --port 8000` +
   `curl -N` z wklejonym surowym strumieniem SSE (szybka wiedza, brak dowodów)
   oraz sesja `bot-core-chat`;
5. próba `BOT_CORE_ENVIRONMENT=production` → proces kończy się błędem;
6. numer zielonego runu CI (`gh run watch`) i tabela regresji
   (`behavioral-tests`).

Do decyzji właściciela (ręczne): PR-06 (domyślne środowisko), oceny scenariuszy
z PR-07, PR-14 (pole `account_id`).


## Dyspozycje autora (2026-11-29)

Wszystkie PR-01…PR-17: **Fix now** (uzupełnienia planu i testów), poza:
- PR-14 (`account_id="dev"`): **Fix differently** — konta i własność rozmowy należą do CORE-14 (S2, D-83); w S0 bez pola, bez zmiany ADR.
- PR-06 domyślne środowisko: `local` (zgodnie z `.env.example`); PR-07 oceny: robocze, do potwierdzenia przez właściciela razem z mapą ryzyk.
- PR-15 telemetria: `telemetry={"auto_configure": False}` jest jawnym argumentem; dokumentacja FastAPI: „An explicit value overrides the environment variable”; eksportera OTLP nie ma w locku. Brak Sentry zapisany jako luka produkcyjna (SH-09, S2).
Plan uzupełniony w sekcji „Uzupełnienia po plan-review”. Wynik po poprawkach: approve (przegląd diffu planu).
