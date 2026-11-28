# SimplyBot — roadmap (przebudowa na bankowego voicebota)

Kanoniczne źródło planu (agent-toolkit `planning-boards`). Tablica
`docs/roadmap-kanban.html` jest widokiem pochodnym. Uruchamiasz ją przez
`python scripts/roadmap_server.py` → http://127.0.0.1:8766/ (komentarze,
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

Statusy: `Planned` · `Ready` · `In progress` · `Blocked` · `Done`. W kolumnie
zależności `MVP` / `P1` oznacza zakres.
Ścieżki: `SH` fundament · `MIG` przebudowa starego kodu · `CORE` bot-core ·
`RAG` integracja z Raggerem · `VA` Track A: głos w przeglądarce ·
`EB` Track B: ElevenLabs · `EVAL` ewaluacja i raport · `OPS` utrzymanie.

## Kamienie milowe

| ID | Kamień milowy | Status | Zależności |
|---|---|---|---|
| M0 | Fundament: agent-toolkit, uv, CI, compose (MVP) | In progress | — |
| M1 | Przebudowa starego SimplyBot: sprzątanie i nowy podział (MVP) | Planned | M0 |
| M2 | bot-core tekstowo: intencje P0, flowy, mock-bank, Ragger (MVP) | Planned | M1, Ragger R-M3 |
| M3 | Track A: rozmowa głosowa w przeglądarce (MVP) | Planned | M2 |
| M4 | Track B: agent ElevenLabs (po MVP Track A) | Planned | M3 |
| M5 | Ewaluacja i raport A vs B (plan później) | Planned | M3, M4 |
| M6 | Utrzymanie i eksperymenty (P1) | Planned | M5 |

## Zadania

### SH — fundament / M0

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| SH-01 | agent-toolkit `init/install/setup/check` (backend) na branchu `rebuild/bank-voicebot` | Done | 2026-11-28; `check: clean` |
| SH-02 | Zbudować indeks Graft (`npx -y @nanonets/graft build`) | Blocked | Wymaga uruchomienia przez właściciela |
| SH-03 | `problem-framing` + `idea-validation`: cel ćwiczenia, kryteria sukcesu A vs B | In progress | MVP · 2026-11-29: `frame.md` gotowy, D-76 czeka na akceptację |
| SH-04 | ADR: granice bot-core / Ragger / mock-bank, kontrakt narzędzi, budżet latencji | In progress | MVP · SH-03 · 2026-11-29: `docs/adr/0001-granice-kontrakty-latencja.md`, D-77…D-84 czekają na akceptację |
| SH-05 | GitHub Actions: Gitleaks + ruff/mypy/pytest (+ frontend) | Planned | MVP · MIG-01 |
| SH-06 | `docker-compose`: bot-core, voice gateway, mock-bank, UI; Ragger z jego repo | Planned | MVP · MIG-02 |
| SH-07 | `docs/testing-strategy.md` (`test-strategy`): ryzyka, abuse case (injection w rozmowie, próba wyłudzenia PIN) | Planned | MVP · SH-04; scenariusze nadużyć z ADR 0001: samodzielne potwierdzenie przez LLM, cudza rozmowa, PII w transkrypcie i Sentry |
| SH-08 | Diagramy Archify: system, Track A, Track B | Done | 2026-11-28; zaakceptowane przez właściciela |
| SH-09 | Sentry SDK w punktach wejścia + test braku PII w eventach | Planned | MVP · MIG-02 |
| SH-10 | `.env.example`: `OPENROUTER_API_KEY`, `ELEVENLABS_API_KEY`, `RAGGER_API_KEY`, `LANGFUSE_*`, `SENTRY_DSN` | Planned | MVP · MIG-01; z ADR 0001: `RAGGER_BASE_URL`, `MOCK_BANK_URL`, `MOCK_BANK_TOKEN`, timeouty etapów |
| SH-11 | Diagram Archify `track-a`: etykieta „Drex Max lub Jev (Q-15)” → Drex Max (D-32); granice z ADR 0001 | Planned | MVP · SH-04 |

### MIG — przebudowa starego SimplyBot / M1

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| MIG-01 | Poetry + rozjechany `requirements.txt` → uv, Python 3.12, uv workspace (`services/bot-core`, `services/mock-bank`, `voice/…`) | Ready | MVP (D-18) |
| MIG-02 | Rozbić `main.py` (548 linii) na routery i serwisy; konfiguracja pydantic-settings | Planned | MVP · MIG-01 |
| MIG-03 | Usunąć upload dokumentów, Qdrant i embeddingi (przejmuje Ragger) | Planned | MVP · RAG-01 |
| MIG-04 | Usunąć stary SDK ElevenLabs 0.2 i zapis mp3 na dysk | Planned | MVP · MIG-02 |
| MIG-05 | langchain 0.0.x / crewai → bezpośredni klient OpenRouter z tool calling | Planned | MVP · MIG-02 |
| MIG-06 | Streamlit → UI SimplyBot (React + Vite): chatbot (tekst) i voicebot („Zadzwoń”), wybór profilu, logowanie | Planned | MVP · MIG-02 (D-64) |
| MIG-07 | Skrypty `tests/` → prawdziwe testy pytest (`behavioral-tests`) | Planned | MVP · SH-07 |
| MIG-08 | README i mkdocs pod nowy cel | Planned | P1 · SH-04 |

### CORE — bot-core / M2

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| CORE-01 | Potwierdzić ~15 intencji P0 w `docs/intents.md` + przykłady wypowiedzi PL | Ready | MVP (D-10) |
| CORE-02 | Klasyfikator intencji LLM (`google/gemini-3.8-flash`, structured output) + próg pewności + dopytanie | Planned | MVP · CORE-01 (D-11, D-27); zwraca `search_query` (ADR 0001 §3) |
| CORE-03 | Drex Max `choice` równolegle z LLM; decyduje LLM, obie decyzje w logach | Planned | MVP · CORE-02 (D-32, D-47) |
| CORE-04 | Zbiór testowy intencji (~150 wypowiedzi) + macierz pomyłek dla LLM i modelu decyzyjnego | Planned | MVP · CORE-02 |
| CORE-05 | Router: intencja → flow (akcja w mock-banku) / Ragger (wiedza) / eskalacja | Planned | MVP · CORE-02 (D-04) |
| CORE-06 | Maszyna stanów: flow per intencja jako dane (kroki, sloty, potwierdzenia, limity prób) | Planned | MVP · CORE-05 (D-12); jedyny wywołujący `commit` (ADR 0001 §4) |
| CORE-07 | Kontekst „dzwonię jako”: wybrana persona (domyślna od razu ustawiona) → dane tylko przez narzędzia mock-banku, wyniki zamaskowane w prompcie; nigdy PIN/hasło/CVV | Planned | MVP · MB-01 (D-05, D-66, D-71) |
| CORE-08 | Generowanie odpowiedzi w bot-core z wyników `/search`: prompt z profilu, cytowanie źródła (głos: krótko, czat: odnośniki), kwoty i IBAN do odczytu, „nie wiem” gdy brak dowodów | Planned | MVP · CORE-05, RAG-01 (D-44, D-63); „IBAN do odczytu” sprzeczne z D-71, do rozstrzygnięcia przed A-14 |
| CORE-09 | Eskalacja: fraud, złość, 2× niezrozumienie → koniec rozmowy + wpis w dashboardzie rozmów (powód, podsumowanie, transkrypt) | Planned | MVP · CORE-06 (D-46) |
| CORE-10 | Guardrails: prompt injection, out-of-scope, brak porad inwestycyjnych, redakcja PII w logach | Planned | MVP · CORE-05 |
| CORE-11 | Tekstowy symulator rozmów (CLI) i endpoint czatu tekstowego | Planned | MVP · CORE-05 |
| CORE-12 | Podgląd rozmów dla admina w UI: osobne rozmowy tekstowe i głosowe z oznaczeniem kanału, transkrypt, nagranie, intencje per tura, wywołania Raggera, eskalacje + link do Langfuse | Planned | MVP · CORE-09 (D-46, D-59, D-73) |
| CORE-13 | Profile bota: głos ElevenLabs, tempo mowy, prompt; wybór profilu przed rozmową | Planned | MVP · CORE-08, VA-04 (D-60) |
| CORE-14 | Konta SimplyBota: login + hasło, role admin / użytkownik, osobne od Raggera | Planned | MVP · MIG-02 (D-61) |
| CORE-15 | Lista 30 akcji w `docs/actions.md` (szkic do weryfikacji) | In progress | MVP · CORE-01 (D-74) |
| MB-01 | mock-core-banking (FastAPI + SQLite): schemat z `docs/actions.md`, 3–5 person w seed, narzędzie = endpoint z parametryzowanym zapytaniem, `audit_log`; testy per narzędzie | Planned | MVP · MIG-02 (D-06, D-66, D-74, D-75); `prepare/commit`, `GET /v1/confirmations/{id}`, narzędzia złożone (ADR 0001 §4) |

### RAG — integracja z Raggerem / M2

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| RAG-00 | Wcześniejsze podejście do RAG właściciela | Done | 2026-11-28: brak, Ragger budowany od nowa |
| RAG-01 | Klient Raggera `/search` w grupie „simplybot”, wywoływany przy każdej wypowiedzi poza akcjami; timeout i fallback | Planned | MVP · Ragger API-01 (D-44, D-58, D-62); interfejs + `FakeKnowledgeClient` mogą ruszyć wcześniej (D-79) |
| RAG-02 | Grupa „simplybot” w Raggerze + klucz API SimplyBota przypisany do niej | Planned | MVP · RAG-01 (D-62); **rozbieżność:** klucze i grupy w Raggerze są w P1 (Ragger D-19, AUTH-06) — decyzja właściciela |
| RAG-03 | Klucz API SimplyBota w Raggerze (przypisany do grup) | Planned | P1 · Ragger AUTH-06; duplikat RAG-02 — do scalenia po decyzji właściciela |
| RAG-04 | Test kontraktowy bot ↔ Ragger (OpenAPI) w CI | Planned | P1 · RAG-01, SH-05 |

### VA — Track A: głos w przeglądarce / M3

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| VA-01 | Przycisk „Zadzwoń (Track A)”: dostęp do mikrofonu, strumień audio po WebSocket | Planned | MVP · MIG-06 (D-14, D-24) |
| VA-02 | Voice gateway: sesja rozmowy, WebSocket audio, przekazywanie tekstu do bot-core | Planned | MVP · CORE-11 |
| VA-03 | STT przez ElevenLabs (streaming, PL) | Planned | MVP · VA-02 (D-24) |
| VA-04 | TTS przez ElevenLabs (streaming, głos PL) | Planned | MVP · VA-02 (D-24) |
| VA-05 | Turn-taking: wykrycie końca wypowiedzi i przerywanie bota (barge-in) w MVP | Planned | MVP · VA-03, VA-04 (Q-19) |
| VA-06 | Frazy wypełniające przy wolnych krokach („chwileczkę, sprawdzam”) | Planned | MVP · VA-05, RAG-01 |
| VA-07 | Pomiar latencji per etap (STT, klasyfikacja, Ragger, LLM, TTS), bez celu w MVP | Planned | MVP · VA-05 (Q-18) |
| VA-08 | Zapis rozmów głosowych: transkrypt + nagranie audio bez retencji, odtwarzanie w podglądzie | Planned | MVP · VA-02 (D-65, D-72) |

### EB — Track B: ElevenLabs / M4

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| EB-01 | Nauka platformy: agent, prompt, głos PL, turn-taking, LLM hostowany | Planned | P1 (D-23, D-25) |
| EB-02 | Konfiguracja agenta jako kod w repo (`voice/elevenlabs`, API/CLI) | Planned | P1 · EB-01 |
| EB-03 | Knowledge Base: te same dokumenty co w Raggerze, wgrywane ręcznie w panelu | Planned | P1 · EB-02 (Q-24) |
| EB-04 | Prompt systemowy z intencjami P0 i zasadami (bez PIN/hasła) | Planned | P1 · EB-02, CORE-01 |
| EB-05 | Workflows / subagenci: karty, wiedza, bezpieczeństwo, eskalacja | Planned | P1 · EB-04 |
| EB-06 | Code tools: symulacja akcji banku na danych w kodzie (blokada karty, saldo) | Planned | P1 · EB-05 |
| EB-07 | System tools: koniec rozmowy, symulowane przekazanie do konsultanta | Planned | P1 · EB-05 |
| EB-08 | Widget ElevenLabs jako przycisk „Zadzwoń (Track B)” w UI SimplyBota | Planned | P1 · MIG-06 |
| EB-09 | Ewaluacja w ElevenLabs: kryteria sukcesu, data collection | Planned | P1 · EB-05 |
| EB-10 | Testy i symulacje rozmów w ElevenLabs na scenariuszach z EVAL-01 | Planned | P1 · EB-09, EVAL-01 |

### EVAL — ewaluacja i raport / M5

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| EVAL-01 | Scenariusze rozmów (persony: zgubiona karta, logowanie, opłaty, fraud, nieczytelna wypowiedź) | Planned | MVP · CORE-01 |
| EVAL-02 | Symulowany rozmówca (LLM) — najpierw Track A, potem oba | Planned | MVP (A) / P1 (B) · EVAL-01, M3 |
| EVAL-03 | Metryki: task success, trafność intencji, zbędne/brakujące wywołania Raggera, latencja, koszt/min | Planned | MVP · EVAL-02 |
| EVAL-04 | Langfuse: trace'y rozmów Track A, scores z symulacji | Planned | MVP · CORE-05 (D-22) |
| EVAL-05 | Raport A vs B: jakość, latencja, koszt, kontrola, vendor lock-in, czas budowy | Planned | MVP · EVAL-03 (D-08) |
| EVAL-06 | Eksperyment: Basal lokalnie vs model decyzyjny przez API | Planned | P1 · CORE-04 (D-31) |

### OPS — utrzymanie / M6

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| OPS-01 | Threat model: wyłudzenia, podszywanie się, social engineering | Planned | P1 · CORE-10 |
| OPS-02 | Retencja i RODO transkryptów | Planned | P1 · VA-08 |
| OPS-03 | Cykl utrzymania: `agent-toolkit update/check`, `implementation-review`, archiwizacja zmian | Planned | SH-01 |

## Komentarze

Najprościej: `python scripts/roadmap_server.py` i przycisk „+ komentarz” na karcie. Ręcznie: dopisuj komentarze do zadań poniżej, jeden na linię, w formacie
`- **ID-ZADANIA** (data, autor): treść`. Tablica pokaże je na karcie zadania.
