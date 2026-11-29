# SimplyBot — roadmap (przebudowa na bankowego voicebota)

Kanoniczne źródło planu (agent-toolkit `planning-boards`). Tablica
`docs/roadmap-kanban.html` jest widokiem pochodnym. Uruchamiasz ją przez
`uv run python scripts/roadmap_server.py` → http://127.0.0.1:8766/ (komentarze,
decyzje).

Kontekst, architektura i rejestr decyzji: `docs/vision.md`. Diagramy:
`docs/architecture/track-a.html` i `track-b.html`. Intencje: `docs/intents.md`.
Otwarte pytania: `docs/open-questions.md`.

**Cel:** bot rozmów dla banku (PL), uruchamiany przyciskiem „Zadzwoń” w
przeglądarce i zbudowany dwa razy: najpierw Track A, Track B po MVP A (D-43).
Wynik to raport A vs B.

- **Track A, własny stos:** bot-core (intencje, flowy, polityki) + Ragger
  (wiedza) + benchmarki; ElevenLabs tylko jako STT/TTS.
- **Track B, całość w ElevenLabs:** agent, Knowledge Base, workflows i code
  tools; bez naszych serwisów.

Statusy: `Planned` · `Ready` · `In progress` · `Blocked` · `Done`. Kolumna
zależności zaczyna się od przyrostu (`S0`…`S6`) albo `P1`.
Ścieżki: `SH` fundament · `MIG` przebudowa starego kodu · `CORE` bot-core ·
`RAG` integracja z Raggerem · `VA` Track A: głos w przeglądarce ·
`EB` Track B: ElevenLabs · `MB` mock-bank · `UI` frontend (spec: `docs/ux/frontend-spec.md`) · `EVAL` ewaluacja i raport ·
`OPS` utrzymanie.

## Kamienie milowe

Cienkie pionowe przyrosty: każdy kamień jest uruchamialny end-to-end i prowadzi
do wersji docelowej; bez prac „poziomych” na zapas. Zadanie fundamentu trafia
do pierwszego przyrostu, który go potrzebuje.

| ID | Kamień milowy | Status | Zależności |
|---|---|---|---|
| S0 | Walking skeleton: UI (czat) → `POST /v1/conversations/{id}/turns` → stub klasyfikatora → `FakeKnowledgeClient` → odpowiedź z cytatem; CI zielone (MVP) | Done | — |
| S1 | Klasyfikator LLM zmierzony na CORE-04 + 1 intencja wiedzowa + 1 flow akcyjny (zastrzeżenie karty, `prepare/commit`) (MVP) | Planned | S0 |
| S2 | Reszta intencji P0, polityki bezpieczeństwa (0 próśb o PIN), konta, podgląd rozmów, Langfuse, Sentry (MVP) | Planned | S1 |
| S3 | Głos w przeglądarce: gateway, ElevenLabs STT/TTS, barge-in, nagrania (MVP Track A) | Planned | S2 |
| S4 | Prawdziwy Ragger zamiast fake (D-85) | Planned | S1, Ragger API-01 i AUTH-06 |
| S5 | Track B: agent ElevenLabs (po MVP Track A, D-43) | Planned | S3 |
| S6 | Raport A vs B (plan ewaluacji później, D-42), potem P1 | Planned | S3, S5 |

## Zadania

### S0 — walking skeleton: tura tekstowa end-to-end, CI zielone / S0

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| SH-01 | agent-toolkit `init/install/setup/check` (backend) na branchu `rebuild/bank-voicebot` | Done | 2026-11-28; `check: clean` |
| SH-02 | Zbudować indeks Graft (`npx -y @nanonets/graft build`) | Done | 2026-11-29: zbudowany przez koordynatora (`node` zamiast `npx` — plik bez prawa wykonania); `graft check` OK |
| SH-03 | `problem-framing` + `idea-validation`: cel ćwiczenia, kryteria sukcesu A vs B | Done | MVP · 2026-11-29: `frame.md` gotowy, D-76 czeka na akceptację; zaakceptowane 2026-11-29 (D-76…D-85) |
| SH-04 | ADR: granice bot-core / Ragger / mock-bank, kontrakt narzędzi, budżet latencji | Done | MVP · SH-03 · 2026-11-29: `docs/adr/0001-granice-kontrakty-latencja.md`, D-84, D-85 przyjęte, D-77…D-83 czekają na akceptację; zaakceptowane 2026-11-29 (D-76…D-85) |
| SH-08 | Diagramy Archify: system, Track A, Track B | Done | 2026-11-28; zaakceptowane przez właściciela |
| MIG-01 | Poetry + rozjechany `requirements.txt` → uv, Python 3.12, uv workspace (`services/bot-core`, `services/mock-bank`, `voice/…`) | Done | MVP (D-18) · 2026-11-29: legacy w `legacy/simplybot/`, `exclude-newer` 14 dni |
| RAG-00 | Wcześniejsze podejście do RAG właściciela | Done | 2026-11-28: brak, Ragger budowany od nowa |
| SH-07 | `docs/testing-strategy.md` (`test-strategy`): ryzyka, abuse case (injection w rozmowie, próba wyłudzenia PIN) | Done | S0 · 2026-11-29: R-01…R-13 (w tym szkic codexa R-01…R-05), abuse R-06…R-08; **oceny do potwierdzenia przez właściciela** |
| SH-10 | `.env.example` (zmienne S0/S1) + tabela w `docs/installation.md`; stary `env.example` usunięty | Done | S0 · 2026-11-29; klucze EL (S3), Langfuse/Sentry (S2), Ragger (S4) dopisywane w swoich przyrostach |
| SH-05 | GitHub Actions: Gitleaks + uv ruff/format/mypy/pytest; tymczasowo także push na `rebuild/bank-voicebot` | Done | S0 · 2026-11-29: run 46202638821 zielony (Gitleaks + Python); tymczasowy trigger na rebuild → SH-13 |
| SH-13 | Usunąć tymczasowy wyzwalacz CI `push: rebuild/bank-voicebot` z `.github/workflows/ci.yml` | Done | S0+ · 2026-11-29: usunięty na `chore/s0-to-main` |
| MIG-02 | bot-core: pydantic-settings + routery `/v1/conversations` i `/turns`; dalsze serwisy dokładane w swoich przyrostach | Done | S0 · MIG-01 (ADR 0001 §2) · 2026-11-29: `config.py` (pydantic-settings), router `/v1/conversations` |
| RAG-01 | `KnowledgeClient` + `FakeKnowledgeClient` (fixture'y w repo), tylko trasa `knowledge` | Done | S0 · MIG-02 (D-44, D-58, D-62, D-79, D-84, D-85) · 2026-11-29: `knowledge.py`, fixture fikcyjnych dokumentów |
| CORE-11 | Kontrakt tury (SSE `sentence`/`final`) + stub klasyfikatora + odpowiedź z szablonu z cytatem + tekstowy CLI | Done | S0 · MIG-02, RAG-01 (D-78) · 2026-11-29: SSE, stub klasyfikatora, szablony, `bot-core-chat` |
| MIG-06 | UI SimplyBot (React + Vite): strona czatu tekstowego na kontrakcie tury; „Zadzwoń”, profile i logowanie dochodzą w S2/S3 | Done | S0 · CORE-11 (D-64) · 2026-11-29: `ui/` czat tekstowy (React+Vite+TS), 24 testy; ręczny przegląd w przeglądarce czeka na właściciela (W-5) |
| SH-12 | CI: job frontendu (lint, typecheck, build) dla UI z MIG-06 | Done | S0 · MIG-06, SH-05 · 2026-11-29: job `ui` w CI (npm ci, audit signatures, Biome, tsc, Vitest, build) |
| SH-11 | Diagram Archify `track-a`: etykieta „Drex Max lub Jev (Q-15)” → Drex Max (D-32); granice z ADR 0001 | Done | S0 · SH-04 · 2026-11-29: overview, track-a, track-b zgodne z ADR 0001; walidacja Archify pass; **akceptacja właściciela (W-1)** |
| MIG-04 | Scalone z MIG-03 | Done | 2026-11-29 |
| MIG-07 | Skrypty `legacy/simplybot/tests/` — nieaktualne, znikają w MIG-03 | Done | 2026-11-29 · testy powstają per przyrost (`behavioral-tests`) |

### S1 — klasyfikator zmierzony + 1 intencja wiedzowa + 1 flow akcyjny / S1

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| CORE-01 | Potwierdzić ~15 intencji P0 w `docs/intents.md` + przykłady wypowiedzi PL | Done | S1 · 2026-11-29: katalog v1 (15 klas) w `docs/intents.md` (codex, ff5aa64); skład P0 → Q-41 |
| CORE-04 | Zbiór testowy intencji v1 (150 wypowiedzi, potoczna mowa, błędy ASR) + walidator i testy | Done | S1 · 2026-11-29: `datasets/intents/` (codex, ff5aa64); 8 rekordów `policy_pending` poza accuracy do Q-46; slot schema → Q-47 |
| CORE-16 | Dataset v1.1: wdrożyć D-91 (usunąć `policy_pending`, 8 rekordów do accuracy) i przypadki wielu intencji wg D-90 | Planned | S1 · CORE-04, przed pierwszym pomiarem CORE-02 |
| CORE-02 | Klasyfikator intencji LLM (`google/gemini-3.8-flash`, structured output) + próg pewności + dopytanie | Planned | S1 · CORE-11, CORE-04 (D-11, D-27); zwraca `search_query` (ADR 0001 §3); macierz pomyłek LLM na CORE-04 |
| CORE-05 | Router: intencja → flow (akcja w mock-banku) / Ragger (wiedza) / eskalacja | Planned | S1 · CORE-02 (D-04, D-84) |
| CORE-07 | Kontekst „dzwonię jako”: wybrana persona (domyślna od razu ustawiona) → dane tylko przez narzędzia mock-banku, wyniki zamaskowane w prompcie; nigdy PIN/hasło/CVV | Planned | S1 · MB-01 (D-05, D-66, D-71) |
| MB-01 | mock-bank: SQLite, 3–5 person w seed, `list_cards`, `block_card` z `prepare/commit`, `GET /v1/confirmations/{id}`, `audit_log`; testy per narzędzie | Done | S1 · MIG-02 (D-06, D-66, D-75, D-80) · 2026-11-29: 4 persony w seed, 19 testów, `GET /v1/audit` (dev) |
| CORE-06 | Maszyna stanów: flow jako dane; w S1 jeden flow — zastrzeżenie karty | Planned | S1 · CORE-05, MB-01 (D-12); jedyny wywołujący `commit` (ADR 0001 §4) |
| CORE-08 | Generowanie odpowiedzi w bot-core z wyników `/search`: prompt z profilu, cytowanie źródła (głos: krótko, czat: odnośniki), kwoty i IBAN do odczytu, „nie wiem” gdy brak dowodów | Planned | S1 · CORE-05, RAG-01 (D-44, D-63); w S1 jedna intencja wiedzowa (`fees_question`); „IBAN do odczytu” sprzeczne z D-71, przed A-14 |
| MIG-05 | langchain 0.0.x / crewai → bezpośredni klient OpenRouter z tool calling | Planned | S1 · CORE-02 |
| MIG-03 | Usunąć `legacy/` w całości (upload, Qdrant, embeddingi, stary SDK EL, Streamlit) | Planned | S1 · CORE-08, MIG-05 |
| UI-00 | Specyfikacja UX frontendu: `docs/ux/frontend-spec.md` (podgląd „pod spodem”, konta i role, ekrany, stany, a11y, plan UI) | Done | S1 · prio — · MIG-06 · 2026-11-29: do akceptacji (W-7); decyzje Q-48…Q-55 |
| UI-01 | Model tury i strumienia w UI: reducer `applyEvent`, `sentences[]`, `client_turn_id`, kody błędów, „Zatrzymaj”, 401/403/429 | Planned | S1 · prio P1 · MIG-06, CORE-11 (spec §4.4) |
| UI-02 | Kontrakt zdarzeń diagnostycznych (propozycja zmian ADR 0001 §2), JSON Schema z bot-core, migawka tury | Planned | S1 · prio P1 · CORE-05, UI-00, Q-49 (spec §4.3) |
| UI-03 | Wybór persony „dzwonię jako” + pasek kontekstu + ostrzeżenie przy „Nowa rozmowa” | Planned | S1 · prio P1 · CORE-07, MB-01 (spec §3.3) |
| UI-04 | Panel „pod spodem” L1/L2 przy turze, chipy, pełny cytat | Planned | S1 · prio P1 · UI-01, UI-02, Q-48 (spec §4) |
| UI-05 | Karta potwierdzenia prepare/commit (wygasanie, anulowanie, niepewny wynik) | Planned | S1 · prio P1 · CORE-06, UI-02, Q-53 (spec §3.2) |

### S2 — reszta P0, bezpieczeństwo, obserwowalność / S2

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| CORE-15 | Lista 30 akcji w `docs/actions.md` (v1) | Done | S2 · CORE-01 (D-74) · 2026-11-29: przyjęta przez właściciela jako v1 (D-93); MB-02 odblokowane |
| MB-02 | mock-bank: pozostałe narzędzia akcji P0 z `docs/actions.md` (w tym złożone `protective_lock`) | Planned | S2 · MB-01, CORE-15 |
| CORE-03 | Drex Max `choice` równolegle z LLM; decyduje LLM, obie decyzje w logach | Planned | S2 · CORE-02 (D-32, D-47); macierz pomyłek Drex Max na CORE-04 |
| CORE-09 | Eskalacja: fraud, złość, 2× niezrozumienie → koniec rozmowy + wpis w dashboardzie rozmów (powód, podsumowanie, transkrypt) | Planned | S2 · CORE-06 (D-46) |
| CORE-10 | Guardrails: prompt injection, out-of-scope, brak porad inwestycyjnych, redakcja PII w logach | Planned | S2 · CORE-05 |
| CORE-14 | Konta SimplyBota: login + hasło, role admin / użytkownik, osobne od Raggera | Planned | S2 · MIG-06 (D-61, D-83) |
| CORE-12 | Podgląd rozmów dla admina w UI: osobne rozmowy tekstowe i głosowe z oznaczeniem kanału, transkrypt, nagranie, intencje per tura, wywołania Raggera, eskalacje + link do Langfuse | Planned | S2 · CORE-09, CORE-14 (D-46, D-59, D-73) |
| EVAL-01 | Scenariusze rozmów (persony: zgubiona karta, logowanie, opłaty, fraud, nieczytelna wypowiedź) | Done | S2 · 2026-11-29: 5 scenariuszy w `datasets/scenarios/` (codex, ff5aa64); kolejność fraud → Q-42 |
| EVAL-02 | Symulowany rozmówca (LLM): tekstowo w S2, głosem po S3, Track B w S5 | Planned | S2 · EVAL-01, CORE-11 |
| EVAL-04 | Langfuse: trace'y rozmów Track A, scores z symulacji | Planned | S2 · CORE-05 (D-22) |
| SH-09 | Sentry SDK w punktach wejścia + test braku PII w eventach | Planned | S2 · MIG-02; test braku PII w eventach (D-83) |
| UI-06 | Stopka eskalacji z powodem; puste i błędne stany UI | Planned | S2 · prio P2 · CORE-09, UI-04 (spec §6) |
| UI-07 | Logowanie, sesja, `GET /v1/me`, router, role, 401/403/429 w UI | Planned | S2 · prio P1 · CORE-14, Q-50 (spec §3.1, §5) |
| UI-08 | Lista i szczegóły rozmów admina na wspólnym inspektorze, L3 + link Langfuse | Planned | S2 · prio P1 · CORE-12, UI-04, UI-07 (spec §3.5–3.6) |
| UI-09 | Zarządzanie kontami i ustawienia | Planned | S2 · prio P2 · UI-07, Q-54 (spec §3.7–3.8) |
| UI-10 | Audyt a11y WCAG 2.2 AA (axe), drawer/arkusz, 360 px; zamyka W-5 | Planned | S2 · prio P2 · UI-04, UI-07 (spec §7) |
| UI-14 | E2E ról (Playwright): brak pól admina w sieci dla `user`, IDOR → 404, AB-1…AB-7, AB-14 | Planned | S2 · prio P1 · UI-07, CORE-14, SH-07 (spec §5.7) |

### S3 — głos w przeglądarce (Track A) / S3

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| VA-01 | Przycisk „Zadzwoń (Track A)”: dostęp do mikrofonu, strumień audio po WebSocket | Planned | S3 · MIG-06 (D-14, D-24) |
| VA-02 | Voice gateway: sesja rozmowy, WebSocket audio, przekazywanie tekstu do bot-core | Planned | S3 · CORE-11 |
| VA-03 | STT przez ElevenLabs (streaming, PL) | Planned | S3 · VA-02 (D-24) |
| VA-04 | TTS przez ElevenLabs (streaming, głos PL) | Planned | S3 · VA-02 (D-24) |
| VA-05 | Turn-taking: wykrycie końca wypowiedzi i przerywanie bota (barge-in) w MVP | Planned | S3 · VA-03, VA-04 (Q-19) |
| VA-06 | Frazy wypełniające przy wolnych krokach („chwileczkę, sprawdzam”) | Planned | S3 · VA-05, RAG-01 |
| VA-07 | Pomiar latencji per etap (STT, klasyfikacja, Ragger, LLM, TTS), bez celu w MVP | Planned | S3 · VA-05 (Q-18) |
| VA-08 | Zapis rozmów głosowych: transkrypt + nagranie audio bez retencji, odtwarzanie w podglądzie | Planned | S3 · VA-02 (D-65, D-72) |
| CORE-13 | Profile bota: głos ElevenLabs, tempo mowy, prompt; wybór profilu przed rozmową | Planned | S3 · CORE-08, VA-04 (D-60) |
| UI-11 | „Moje rozmowy”, eksport i usunięcie danych, ostrzeżenie o nagraniach | Planned | S3 · prio P1 · UI-07, OPS-02, Q-51, Q-52 (spec §3.8, §5.5) |
| UI-12 | Widok głosu: `callMachine`, `TurnTransport` WS, stany, transkrypt, etapy głosu w panelu | Planned | S3 · prio P1 · VA-01, VA-02, UI-01 (spec §3.4, §4.6) |
| SH-06 | `docker-compose` (wygoda, nie wymóg): bot-core, voice gateway, mock-bank, UI | Planned | S3 · VA-02 |

### S4 — prawdziwy Ragger zamiast fake / S4

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| RAG-02 | Przełączenie na prawdziwego Raggera: `HttpKnowledgeClient`, grupa „simplybot” + klucz API SimplyBota | Planned | S4 · RAG-01, Ragger API-01, Ragger AUTH-06 (D-62, D-85) |
| RAG-03 | Scalone z RAG-02 | Done | 2026-11-29 · D-85 |
| RAG-04 | Test kontraktowy bot ↔ Ragger (OpenAPI) w CI | Planned | S4 · RAG-02, SH-05 |

### S5 — Track B: ElevenLabs / S5

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| EB-01 | Nauka platformy: agent, prompt, głos PL, turn-taking, LLM hostowany | Planned | S5 · (D-23, D-25) |
| EB-02 | Konfiguracja agenta jako kod w repo (`voice/elevenlabs`, API/CLI) | Planned | S5 · EB-01 |
| EB-03 | Knowledge Base: te same dokumenty co w Raggerze, wgrywane ręcznie w panelu | Planned | S5 · EB-02 (Q-24) |
| EB-04 | Prompt systemowy z intencjami P0 i zasadami (bez PIN/hasła) | Planned | S5 · EB-02, CORE-01 |
| EB-05 | Workflows / subagenci: karty, wiedza, bezpieczeństwo, eskalacja | Planned | S5 · EB-04 |
| EB-06 | Code tools: symulacja akcji banku na danych w kodzie (blokada karty, saldo) | Planned | S5 · EB-05 |
| EB-07 | System tools: koniec rozmowy, symulowane przekazanie do konsultanta | Planned | S5 · EB-05 |
| EB-08 | Widget ElevenLabs jako przycisk „Zadzwoń (Track B)” w UI SimplyBota | Planned | S5 · MIG-06 |
| UI-13 | Układ Track B (widżet EB-08) z ograniczonym panelem „brak danych” | Planned | S5 · prio P2 · EB-08, UI-12 (spec §3.4) |
| EB-09 | Ewaluacja w ElevenLabs: kryteria sukcesu, data collection | Planned | S5 · EB-05 |
| EB-10 | Testy i symulacje rozmów w ElevenLabs na scenariuszach z EVAL-01 | Planned | S5 · EB-09, EVAL-01 |

### S6 — raport A vs B, potem P1 / S6

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| EVAL-03 | Metryki: task success, trafność intencji, zbędne/brakujące wywołania Raggera, latencja, koszt/min | Planned | S6 · EVAL-02 |
| EVAL-05 | Raport A vs B: jakość, latencja, koszt, kontrola, vendor lock-in, czas budowy | Planned | S6 · EVAL-03, S5 (D-08) |
| EVAL-06 | Eksperyment: Basal lokalnie vs model decyzyjny przez API | Planned | P1 · CORE-04 (D-31) |
| MIG-08 | README i mkdocs pod nowy cel | Planned | P1 · S2 |
| OPS-01 | Threat model: wyłudzenia, podszywanie się, social engineering | Planned | P1 · CORE-10 |
| OPS-02 | Retencja i RODO transkryptów | Planned | P1 · VA-08 |
| OPS-03 | Cykl utrzymania: `agent-toolkit update/check`, `implementation-review`, archiwizacja zmian | Planned | P1 · SH-01 |

## Czeka na właściciela

Jedno miejsce na decyzje i akceptacje, które blokują albo zamykają pracę.
Aktualizowane przy każdej zmianie statusu.

| # | Co | Gdzie | Blokuje |
|---|---|---|---|
| W-1 | Akceptacja zaktualizowanych diagramów Archify (system, Track A, Track B) | `docs/architecture/overview.html`, `track-a.html`, `track-b.html` | formalne zamknięcie SH-11 |
| W-2 | Potwierdzenie ocen wpływu i prawdopodobieństwa R-01…R-13 oraz scenariuszy zmiany S0 | `docs/testing-strategy.md`, `.agent/context/archive/s0-01-bot-core-turn/plan.md` | nic (do tego czasu mapa to szkic; głębokość testów się nie obniża) |
| W-3 | Licencja projektu: README nie deklaruje już MIT, bo w repo nie ma pliku `LICENSE` | `README.md` | publikację repo jako open source |
| W-5 | Ręczny przegląd UI w prawdziwej przeglądarce: Tab/fokus, czytnik ekranu, 360 px, reduced-motion, cele 44 px | `ui/` (`npm run dev`) | nic (testy automatyczne zielone) |
| W-6 | Przegląd i merge PR `chore/s0-to-main` → `main` (całe S0 + MB-01); lista akcji v1 (D-93) już przyjęta | PR `chore/s0-to-main` | start S1 na `main` |
| W-7 | Akceptacja specyfikacji UX frontendu, decyzje Q-48…Q-55 i oceny scenariuszy nadużyć AB-1…AB-15 (w tym podniesienie R-08); diagram Archify przepływu ekranów przed UI-02/UI-07 | `docs/ux/frontend-spec.md`, `docs/open-questions.md` | start UI-02 i UI-07 |
| W-4 | Aktualizacja skilla Archify 3.0.1 → 3.3.2 (bez zgody nie aktualizujemy) | `.agents/skills/archify` | nic |

## Komentarze

Najprościej: `uv run python scripts/roadmap_server.py` i przycisk „+ komentarz” na karcie. Ręcznie: dopisuj komentarze do zadań poniżej, jeden na linię, w formacie
`- **ID-ZADANIA** (data, autor): treść`. Tablica pokaże je na karcie zadania.
