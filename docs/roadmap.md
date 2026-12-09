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
Wynik to raport A vs B (zakres wariantów B: Q-55).

- **Track A, własny stos:** bot-core (intencje, flowy, polityki) + Ragger
  (wiedza) + benchmarki; ElevenLabs tylko jako STT/TTS.
- **Track B, dwaj dostawcy (D-97):** Gemini Live + ElevenLabs Agents,
  przełączalne; ADR 0002. Część EB nadal w panelu EL; przełącznik i Gemini
  Live wymagają kodu w tym repo.

Statusy: `Planned` · `Ready` · `In progress` · `Blocked` · `Done`. Kolumna
zależności zaczyna się od przyrostu (`S0`…`S6`) albo `P1`.
Ścieżki: `SH` fundament · `MIG` przebudowa starego kodu · `CORE` bot-core ·
`RAG` integracja z Raggerem · `VA` Track A: głos w przeglądarce ·
`EB` Track B: ElevenLabs · `GL` Track B: Gemini Live · `TB` Track B: wspólne ·
`MB` mock-bank · `EVAL` ewaluacja i raport · `OPS` utrzymanie.

## Kolejność właściciela (2026-12-01, po Track A na main)

**Track A (MVP S0–S4) — Done** na `main`. Fale 2026-12-01 scalone: F1 upload PDF z
SimplyBota do grupy `simplybot` (UI admin **Dokumenty grupy** + proxy
`/v1/admin/group-documents`; #181, #182, #183), F2 kwoty tylko z cytowanych fragmentów
(#185), F3 ustawienia głosu per konto (#186, #187), F4 reguły odpowiedzi i prompt
niepewności (#188, #189). Bez reindeksu PKOBP.

**G2 (TOiPA, poprawki bot-core po G1):** przyczyny faili 6–10: (1) model odpowiedzi
dostawał jako `question` zapytanie wyszukiwania („Opłata za kartę”), więc nie widział, że
fragment dotyczy innej czynności; (2) pytanie o opłatę bez produktu i tematu szło w
domyślne „prowadzenie rachunku oszczędnościowego” (0 zł w id 9 i 10); (3) zapytanie nie
niosło czynności (Express Elixir, przewalutowanie, poza EOG, oddział). Poprawka: pytanie
klienta (po redakcji PII) do answerera, allowlista `fee_detail` w zapytaniu, lokalne
dopytanie przy opłacie zależnej od produktu bez produktu w sesji, reguła trafności w
`answer_rules.txt`. Kompromis: zawęża decyzję F4 („z LLM dopytanie decyduje prompt”) dla
`account`/`card_replacement`/brak tematu — stawka z definicji zależy tam od produktu.
Weryfikacja live wg [eval/toipa-g2-verify.md](eval/toipa-g2-verify.md). Bez ontologii.

**G1–G3 (TOiPA) — Done (2026-12-01/02).** Paczka scenariuszy, fixów i voice: raport
[eval/toipa-g1-g2-report.html](eval/toipa-g1-g2-report.html). **Koniec pracy na dziś
(2026-12-02).** Od następnej sesji startujemy od faz H poniżej (oba repo: SimplyBot +
Ragger). Przed lub równolegle z H: **aktualizacja Archify** (diagramy
`docs/architecture/*`) oraz **dokumentacji** (roadmap, vision/ACL/API, eval) do stanu po
F1–F5 i G1–G3.

### Następna kolejka — fazy H (start po 2026-12-02)

Źródło: wnioski G1→G2. Status startowy: `Ready`. Ontologia / pełny reindeks PKOBP =
poza H (decyzja właściciela).

| Faza | Wymagania | Zakres | Done gdy |
|---|---|---|---|
| **H0** | Sync Archify + dokumentacja po F/G | Diagramy Archify (system, Track A/B); docs (roadmap, architecture, eval, kontrakty bot↔Ragger) | **Done** na branchu `docs/h0-sync` (Archify pass overview/track-a/track-b); merge na `main` osobno |
| **H1** | W1 trafność czynności; W3 paritet SB↔Ragger | Id **7, 8, 1–3**: cytat = właściwa pozycja TOiPA; jeśli Ragger zalicza, a bot-core odmawia/dopytuje → fix integracji (tytuł dokumentu, query, próg clarify) | Macierz live: 7/8/1–3 bez „sąsiedniej” pozycji; regresja clarify 6/9/10 trzyma — **In progress** (`feat/h1-toipa-parity`): D-106 (dopytujemy, nie strzelamy): live 1, 8 = odpowiedź z cytatem; 2, 3, 7 = dopytanie |
| **H2** | W6 stabilność tury; W7 stream vs final | **In progress** (`feat/h2-turn-stability`): fix redakcji logów (`args`); `turn failed` + kod przyczyny w logu/Debug/UI; final `knowledge_answer` rozstrzyga treść; link Rozmowy→Debug | Brak „problem techniczny” bez przyczyny; smoke F4-REV-02 PASS |
| **H3** | W4 retrieval „poza EOG” | Ragger id 3 (0 fragmentów): rewrite query i/lub decyzja o indeksie — **bez** cichego full reindeksu PKOBP | Id 3: fragmenty albo świadoma odmowa; zapis decyzji właściciela |
| **H4** | W5 polityka właściciela; W8 pomiar N× | Decyzja id 5 (`abstain` vs stawka w TOiPA) i id 7 (dopytać vs wszystkie stawki); ocena TOiPA na N przebiegach, pełna macierz 1–10 | Scenariusze zaktualizowane; macierz po N runach; kryteria zaliczenia domknięte |

**Track B (D-97, 2026-12-06):** S5 = Gemini Live **i** ElevenLabs Agents z
przełącznikiem. Zadania `TB-*` / `GL-*` oraz mint tokenów / widget (EB-08) to
**kod w repo**. Prace wyłącznie panelowe (`EB-01`…`EB-07`, `EB-09`…`EB-10`)
zostają u właściciela w ElevenLabs i **nie blokują** Track A / faz H; nie są już
„całym Track B poza kodem”. Architektura: ADR 0002; pytania Q-51…Q-55.

**Faza 4 (#188, #189, Done):** zasady odpowiedzi (nie zgadywać, nie
halucynować, dopytać przy niepewności) → **prompt systemowy**, nie stan w bazie.
`prompts/answer_rules.txt` doklejany zawsze do promptu odpowiedzi (domyślny, admin,
profil głosu); model zwraca `needs_clarification` → pytanie doprecyzowujące bez cytatów
(liczby tylko z dokumentów). Router: `fees_question` bez produktu przy dostępnym LLM idzie
do wiedzy i dopytanie decyduje prompt; bez LLM lokalne dopytanie bez zaszytej listy kont.
Prompt klasyfikatora: słownictwo bankowe PL, niepewność → niższe `confidence`/`unclear`,
zakaz dopisywania nazw produktów. **Nie robimy** trwałego `product_id` w DB — produkt
żyje tylko w pamięci sesji (`Conversation.product_id`). Ontologia produktów = P1 (CORE-17, w tabeli S6/P1).

## Kolejność właściciela (2026-11-30) — historyczne

Fokus wtedy: **czat tekstowy (D) + ścieżka E (Ragger/Źródła) — stabilność**. Ścieżka E /
RAG-02 **Done** (#64, #67), S4 **Done**. **Odłożone** (nie ruszać): `VA`/`EB` (głos),
`EVAL` (pełna ewaluacja), `OPS` na zapas.

Stabilność czatu (UI, bez zmian kontraktu API): fokus po wysłaniu, po logowaniu i po powrocie z
Ustawień (#93, #96, #102, #134); rozmowa i transkrypt przeżywają zmianę ekranu, przewijanie po
powrocie, tura kończąca się w ukrytym czacie (#99, #107, #117); szkic po wygaśnięciu sesji wraca raz
(#121); tytuł strony per ekran (#105, #117); composer/„Wyślij” z `disabled` i `aria-busy`, blokada
„Nowa rozmowa” podczas tury, status „Łączę…” (#140, #142, #144, #146); panel Źródła: jeden otwarty,
locator osobno, bez duplikatów (#136, #137, #138, #140); Użytkownicy/Ustawienia: pola `disabled`
podczas zapisu (#133, #135).

G4 (2026-12-01): ścieżka E domknięta po G3 — PR #157 (`2a63f1b`): surowa odpowiedź Raggera w `final` i widoku admina + regresje wiedzy (CORE-08, RAG-02/04 bez zmiany statusu). `EVAL` nadal odłożone — bez zmian statusów.

## MVP minimum (właściciel, 2026-11-30)

Priorytet do zielonego „działa lokalnie” (poza MVP: płatny Langfuse ingest, bench, Track B, głos).
Ścieżki po stronie SimplyBota:

| # | Ścieżka | Status | Dowód |
|---|---|---|---|
| 3 | Tura w czacie → odpowiedź bota (klasyfikator + flow/wiedza) | Done | czat + bot-core na `main`; `ADMIN_LOGIN`/`ADMIN_PASSWORD` (#68); CI zielone |
| 4 | Ta sama tura przy `BOT_CORE_KNOWLEDGE_CLIENT=http` dostaje fragmenty z Ragger `/v1/search` (Źródła/cytaty), nie Fake | Done | live `fees_question` → cytowania + „Źródła”; admin `citations` + `trace_id` (UI link Langfuse z `trace_id`); Bearer + timeouty + `safe_query` (#64); proxy `/v1`→`:8080` (#67) |

Ścieżki 1–2 (upload PDF → ingest, `/v1/answer`) są po stronie Raggera.

## Kamienie milowe

Cienkie pionowe przyrosty: każdy kamień jest uruchamialny end-to-end i prowadzi
do wersji docelowej; bez prac „poziomych” na zapas. Zadanie fundamentu trafia
do pierwszego przyrostu, który go potrzebuje.

| ID | Kamień milowy | Status | Zależności |
|---|---|---|---|
| S0 | Walking skeleton: UI (czat) → `POST /v1/conversations/{id}/turns` → stub klasyfikatora → `FakeKnowledgeClient` → odpowiedź z cytatem; CI zielone (MVP) | Done | — |
| S1 | Klasyfikator LLM zmierzony na CORE-04 + 1 intencja wiedzowa + 1 flow akcyjny (zastrzeżenie karty, `prepare/commit`) (MVP) | Done | S0 |
| S2 | Reszta intencji P0, polityki bezpieczeństwa (0 próśb o PIN), konta, podgląd rozmów, Langfuse Cloud (MVP; Sentry wycofany z zakresu) | Done | S1 · wszystkie zadania S2 Done (2026-12-01) |
| S3 | Głos w przeglądarce: gateway, ElevenLabs STT/TTS, barge-in, nagrania (MVP Track A) | Done | S2 · Track A MVP domknięty (S0–S4 Done) |
| S4 | Prawdziwy Ragger zamiast fake (D-85) | Done | S1 · RAG-02/04 Done: live tura z fragmentami Raggera + Źródła w czacie (#64, #67); golden/`ragger-bench` poza MVP |
| S5 | Track B: Gemini Live + ElevenLabs Agents, przełączalny (D-97; po MVP Track A, D-43) | In progress | S3 · ADR 0002 · kod: TB/GL/EB-08; panel: EB-01… |
| S6 | Raport A vs B (plan ewaluacji później, D-42; zakres wariantów B: Q-55), potem P1 | Planned | S3, S5 |

## Zadania

### S0 — walking skeleton: tura tekstowa end-to-end, CI zielone / S0

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| SH-01 | agent-toolkit `init/install/setup/check` (backend) na branchu `rebuild/bank-voicebot` | Done | 2026-11-28; `check: clean` |
| SH-02 | Zbudować indeks Graft (`npx -y @nanonets/graft build`) | Done | 2026-11-29: zbudowany przez koordynatora (`node` zamiast `npx` — plik bez prawa wykonania); `graft check` OK |
| SH-03 | `problem-framing` + `idea-validation`: cel ćwiczenia, kryteria sukcesu A vs B | Done | MVP · 2026-11-29: `frame.md` gotowy, D-76 czeka na akceptację; zaakceptowane 2026-11-29 (D-76…D-85) |
| SH-04 | ADR: granice bot-core / Ragger / mock-bank, kontrakt narzędzi, budżet latencji | Done | MVP · SH-03 · 2026-11-29: `docs/adr/0001-granice-kontrakty-latencja.md`, D-84, D-85 przyjęte, D-77…D-83 czekają na akceptację; zaakceptowane 2026-11-29 (D-76…D-85) |
| SH-08 | Diagramy Archify: system, Track A, Track B | Done | 2026-11-28; zaakceptowane przez właściciela |
| MIG-01 | Poetry + rozjechany `requirements.txt` → uv, Python 3.12, uv workspace (`services/bot-core`, `services/mock-bank`, `voice/…`) | Done | MVP (D-18) · 2026-11-29: wtedy legacy w `legacy/simplybot/` (usunięte w MIG-03), `exclude-newer` 14 dni |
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
| MIG-07 | Skrypty starych testów prototypu — nieaktualne, usunięte wraz z MIG-03 | Done | 2026-11-29 · testy powstają per przyrost (`behavioral-tests`) |

### S1 — klasyfikator zmierzony + 1 intencja wiedzowa + 1 flow akcyjny / S1

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| CORE-01 | Potwierdzić ~15 intencji P0 w `docs/intents.md` + przykłady wypowiedzi PL | Done | S1 · 2026-11-29: katalog v1 (15 klas) w `docs/intents.md` (codex, ff5aa64); skład P0 → Q-41 |
| CORE-04 | Zbiór testowy intencji v1 (150 wypowiedzi, potoczna mowa, błędy ASR) + walidator i testy | Done | S1 · 2026-11-29: `datasets/intents/` (codex, ff5aa64); historyczny v1; politykę i sloty zatwierdzono w D-91/D-92, aktualizacja → CORE-16 |
| CORE-16 | Dataset v1.1: D-91 (8 odmów w accuracy) i wiele intencji wg D-90 | Done | S1 · 2026-11-29: 160 rekordów, walidator/testy zielone; feat/s1-classifier; przed pomiarem CORE-02 |
| CORE-02 | Klasyfikator intencji LLM (`google/gemini-3.8-flash`, structured output) + próg pewności + dopytanie | Done | S1 · 2026-11-29: httpx/tool calling, próg 0.75, D-90; gold v1.1 156/160 (97.5%), single 146/150, multi 10/10; koszt usage 0.25779225 USD; raport `datasets/intents/reports/core-02-v1.1.md`; Claude REV-01…04 Fix now (PII na wire, drop slotów, spend limit, price margin) |
| CORE-05 | Router: intencja → flow (akcja w mock-banku) / Ragger (wiedza) / eskalacja | Done | S1 · CORE-02 (D-04, D-84) · 2026-11-29: `router.py` + `start_flow`; follow-up REV-01…08; verification close U-1…U-3: asercja braku commit, frazy porzucenia, U-2 Skip |
| CORE-07 | Kontekst „dzwonię jako”: wybrana persona (domyślna od razu ustawiona) → dane tylko przez narzędzia mock-banku, wyniki zamaskowane w prompcie; nigdy PIN/hasło/CVV | Done | S1 · MB-01 (D-05, D-66, D-71) · 2026-11-29: `PromptSafeResult`, allowlista + `_FREE_SECRET` z wypełniaczami; verification close |
| MB-01 | mock-bank: SQLite, 3–5 person w seed, `list_cards`, `block_card` z `prepare/commit`, `GET /v1/confirmations/{id}`, `audit_log`; testy per narzędzie | Done | S1 · MIG-02 (D-06, D-66, D-75, D-80) · 2026-11-29: 4 persony w seed, 19 testów, `GET /v1/audit` (dev) |
| CORE-06 | Maszyna stanów: flow jako dane; w S1 jeden flow — zastrzeżenie karty | Done | S1 · CORE-05, MB-01 (D-12); jedyny wywołujący `commit` (ADR 0001 §4) · start w CORE-05; verification close: R-10 ReadTimeout, store TTL, wyjątek continue_flow |
| CORE-08 | Generowanie odpowiedzi w bot-core z wyników `/search`: prompt z profilu, cytowanie źródła (głos: krótko, czat: odnośniki), kwoty i IBAN do odczytu, „nie wiem” gdy brak dowodów | Done | S1 · CORE-05, RAG-01 (D-44, D-63); 2026-11-29: `answer.py` + tool `answer_knowledge`, cytaty lokalne, „nie wiem” przy braku hitów lub niepoprawnej odpowiedzi modelu (bez leksykalnej bramki query↔chunk), redakcja PII; REV CORE-02 domknięte na tym samym branchu; „IBAN do odczytu” sprzeczne z D-71, przed A-14 · UI czatu: lista „Źródła” (title, locator) pod turą bota z `final.citations`, bezpieczne parsowanie w `streamTurn` (#48); lista zwijana przyciskiem „Źródła” (domyślnie zwinięta, `aria-expanded`/`aria-controls`) (#51)· cytaty i zapytania: zapytanie złożone wyłącznie z PII (po redakcji same `[pesel]`/`****`) nie idzie do Raggera, tylko dopytanie (#143); testy cytowania: locator w czacie bez głosu, deduplikacja indeksów, model widzi tylko 3 dokumenty i nie zacytuje czwartego (#141); duplikaty źródeł z kilku trafień pokazywane raz w czacie (#137) i w podglądzie admina (#139) · G3: surowa odpowiedź Raggera (`ragger_response`/`SearchResult.raw_response`) trafia do SSE `final` i widoku tury admina (też przy `no_evidence`; przy niedostępnym Raggerze bez wycieku); `KnowledgeAnswerer` wypełnia `knowledge_answer`; testy regresji offline (Źródła/cytaty, raw JSON, `no_evidence`, `unavailable`, kanał tekstowy nigdy nie mówi „Nie dosłyszałem”) — PR #157 scalony (`2a63f1b`) |
| MIG-05 | langchain 0.0.x / crewai → bezpośredni klient OpenRouter z tool calling | Done | S1 · 2026-11-29: bot-core używa httpx i walidowanego function tool; bez nowych frameworków; legacy usunięte w MIG-03 |
| MIG-03 | Usunąć `legacy/` w całości (upload, Qdrant, embeddingi, stary SDK EL, Streamlit) | Done | S1 · 2026-11-29: usunięte; zależność CORE-08/MIG-05 zniesiona (koordynator: nowe ścieżki nie używają legacy); kod przed usunięciem: `50bea29` |

### S2 — reszta P0, bezpieczeństwo, obserwowalność / S2

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| CORE-15 | Lista 30 akcji w `docs/actions.md` (v1) | Done | S2 · CORE-01 (D-74) · 2026-11-29: przyjęta przez właściciela jako v1 (D-93); MB-02 odblokowane |
| MB-02 | mock-bank: pozostałe narzędzia akcji P0 z `docs/actions.md` (w tym złożone `protective_lock`) | Done | S2 · MB-01, CORE-15 · 2026-11-29: 9 nowych narzędzi, wspólny `confirm.py`, +39 testów; draft PR |
| CORE-03 | Drex Max `choice` równolegle z LLM; decyduje LLM, obie decyzje w logach | Done | S2 · CORE-02 (D-32, D-47); macierz pomyłek Drex Max na CORE-04 · na `main` (#33): Drex Max `choice` best-effort w tle obok decyzji LLM (LLM decyduje, obie decyzje w jednym logu INFO, błąd/limit Drex nie wpływa na wynik); kontrakt wg dokumentacji Decisions API, **bez wywołań live** |
| CORE-09 | Eskalacja: fraud, złość, 2× niezrozumienie → koniec rozmowy + wpis w dashboardzie rozmów (powód, podsumowanie, transkrypt) | Done | S2 · CORE-06 (D-46) · independent-review Fix now REV-01…09 + second-pass APPROVE; `caller_anger` w katalogu (emisja LLM → CORE-02); protective_lock przy fraud → MB-02; UI → CORE-12 |
| CORE-10 | Guardrails: prompt injection, out-of-scope, brak porad inwestycyjnych, redakcja PII w logach | Done | S2 · CORE-05; 2026-11-29: `guardrails.py` + filtr logów, testy R-06…R-09 (`feat/s2-guardrails`, #11) |
| CORE-14 | Konta SimplyBota: login + hasło, role admin / użytkownik, osobne od Raggera | Done | S2 · MIG-06 (D-61, D-83) · 2026-11-29: `feat/s2-accounts`· bootstrap `ADMIN_LOGIN`/`ADMIN_PASSWORD` (#68): skip ≥12 **tylko** poza `production`; w `production` polityka obowiązuje (albo hash `BOOTSTRAP_ADMIN_*`); `POST /v1/accounts` zawsze ≥12; live login + tura (#69); ekran „Użytkownicy” (#72) z podpowiedzią „Minimum 12 znaków” i obsługą `weak_password` (#81); konto z hasłem tymczasowym dostaje `403 password_change_required` na czacie/API do czasu zmiany hasła (test regresji #81); Ustawienia: hint ≥12 + czytelne `weak_password`/`invalid_credentials` (#82); „Zaloguj się” z prawdziwym `disabled` (#84); czat: „Wyślij” też z `disabled` przy pustym szkicu lub trwającej/zakończonej turze (#86) |
| CORE-12 | Podgląd rozmów dla admina w UI: osobne rozmowy tekstowe i głosowe z oznaczeniem kanału, transkrypt, nagranie, intencje per tura, wywołania Raggera, eskalacje + link do Langfuse | Done | S2 · CORE-09, CORE-14 (D-46, D-59, D-73) · API (#20) + UI (#23): lista z kanałem, transkrypt, intencje i źródła per tura, eskalacja; `trace_id` = `conversation_id`; link „Otwórz w Langfuse” z `langfuse_url` (#30) albo fallback Cloud z `trace_id` w UI (#47); filtr `?channel=` (#44); detal pokazuje `trace_id` (ślad) obok linku Langfuse + testy trackability (#75); eskalacja jako badge na liście, Escape zamyka detal, link Langfuse z informacją o nowej karcie (#110); detal: badge eskalacji (#129), fokus na nagłówku po otwarciu (#128), komunikat przy pustym transkrypcie (#130), widoczna wskazówka „nowa karta” przy Langfuse (#127). Źródła w transkrypcie bez duplikatów i bez końcowego przecinka przy pustym locatorze (#139). Nav: „Rozmowy” + „Użytkownicy” (#72; wcześniej martwy wpis ukryty w #69). **Nagranie głosu:** VA-08 (`has_recording` + GET recording). **Poza API:** wywołania Raggera |
| CORE-18 | Zakładka Debug (admin): ślad tury bot-core — prompty, klasyfikator↔Drex, Ragger, mock-bank, outcome; `GET …/debug`; link z „JSON Raggera” + z widoku Rozmowy | In progress | S2 · CORE-12 (D-105) · H2 (#213); czyta `pending_clarification` (#211) i `technical:<code>` (#213); Track B / CORE-17 nietknięte; ID CORE-18 (CORE-16 = dataset v1.1) |
| EVAL-01 | Scenariusze rozmów (persony: zgubiona karta, logowanie, opłaty, fraud, nieczytelna wypowiedź) | Done | S2 · 2026-11-29: 5 scenariuszy w `datasets/scenarios/` (codex, ff5aa64); kolejność fraud → Q-42 |
| EVAL-02 | Symulowany rozmówca (LLM): tekstowo w S2, głosem po S3, Track B w S5 | Done | S2 · 2026-12-01: zatwierdzone wznowienie EVAL-02; rzeczywisty LLMCaller + klasyfikator/answerer przez wspólny OpenRouterClient i budżet; `--llm` / `EVAL_SIMULATOR_LLM=1`, domyślnie stub; SC-01…SC-06, raport JSON/MD, testy MockTransport bez live calli; `verified=false` (deklaracja rozmówcy), jakość live niezmierzona; głos/Track B poza S2 |
| EVAL-04 | Langfuse Cloud: trace'y rozmów Track A, scores z symulacji | Done | S2 · CORE-05 (D-22) · na `main` (#10): redakcja PII, interfejs `tracer.score` dla EVAL-02; cel = Langfuse Cloud (`LANGFUSE_HOST`), nie lokalny Docker; bez płatnego przebiegu · domyślny host Cloud EU na `main` (#22); poprawka PII/UUID w testach tracingu (#35); score `simulation_pass` (1.0/0.0 wg zgodności z `expected`, bez transkryptu; no-op bez kluczy) z symulacji do trace'u rozmowy (#40); instrukcja w `docs/installation.md` (#45)· tury rozpoczęte podczas aktywnego flow (kontynuacja i przerwanie) mają teraz trace w Langfuse z klasyfikatorem i spanem router/respond (#145) |
| SH-09 | Sentry SDK w punktach wejścia + test braku PII w eventach | Done | S2 · **wycofane decyzją właściciela** (Sentry poza zakresem). Kod i zmienne `*_SENTRY_*` są jeszcze na `main` (#8); usunięcie robi osobna zmiana w `services/` — po jej merge usunąć też `docs/monitoring.md` i wiersze Sentry w `docs/installation.md` / `.env.example` |

### S3 — głos w przeglądarce (Track A) / S3

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| VA-01 | Przycisk „Zadzwoń (Track A)”: dostęp do mikrofonu, strumień audio po WebSocket | Done | S3 · UI „Zadzwoń” + WS (#167); Q-49/Q-50 zamknięte D-95/D-96 |
| VA-02 | Voice gateway: sesja rozmowy, WebSocket audio, przekazywanie tekstu do bot-core | Done | S3 · szkielet gateway (#165) |
| VA-03 | STT przez ElevenLabs (streaming, PL) | Done | S3 · ElevenLabs streaming STT (#168) |
| VA-04 | TTS przez ElevenLabs (streaming, głos PL) | Done | S3 · ElevenLabs streaming TTS PL (#168) |
| VA-05 | Turn-taking: wykrycie końca wypowiedzi i przerywanie bota (barge-in) w MVP | Done | S3 · VA-03, VA-04 (#169)|
| VA-06 | Frazy wypełniające przy wolnych krokach („chwileczkę, sprawdzam”) | Done | S3 · VA-05, RAG-01 · SSE `filler` → gateway TTS + UI (regresje gateway/UI)|
| VA-07 | Pomiar latencji per etap (STT, klasyfikacja, Ragger, LLM, TTS), bez celu w MVP | Done | S3 · VA-05 (Q-18) · #171|
| VA-08 | Zapis rozmów głosowych: transkrypt + nagranie audio bez retencji, odtwarzanie w podglądzie | Done | S3 · nagrania i odtwarzanie w adminie (#172) |
| CORE-13 | Profile bota: głos ElevenLabs, tempo mowy, prompt; wybór profilu przed rozmową | Done | S3 · CORE-08, VA-04 (D-60) · #173 |
| VA-09 | Ustawienia głosu per konto (Faza 3): `voice_id`, tempo, profil (prompt z profilu admina); gateway czyta efektywną konfigurację z bot-core | Done | S3 · CORE-13 · `feat/f3-voice-settings`; bez Track B |
| VA-10 | Token serwisowy gateway → bot-core (obok przekazanej sesji konta); ADR 0001 §2 | In progress | P1 · deploy · D-94 (Q-48); lokalnie wystarczy cookie sesji |
| SH-06 | `docker-compose` (wygoda, nie wymóg): bot-core, voice gateway, mock-bank, UI | Done | S3 · docker compose Track A (#174) |

### S4 — prawdziwy Ragger zamiast fake / S4

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| RAG-02 | Przełączenie na prawdziwego Raggera: `HttpKnowledgeClient`, grupa „simplybot” + klucz API SimplyBota | Done | S4 · `#14`/`#18` http domyślnie; `#61` live search; `#64` Bearer (+X-API-Key), timeouty OpenRouter, `safe_query` pod taryfę; żywa tura z `final.citations` + UI „Źródła” + admin `citations`/`trace_id` (obszar E) · RAG-01, Ragger API-01, Ragger AUTH-06 (D-62, D-85)· test na poziomie tury: bot pyta Raggera tylko o grupę `simplybot` (D-62), `top_k=3`, świeży `trace_id` na turę (#147) |
| RAG-03 | Scalone z RAG-02 | Done | 2026-11-29 · D-85 |
| RAG-04 | Test kontraktowy bot ↔ Ragger (OpenAPI) w CI | Done | S4 · stub offline (#15) + walidacja request/SearchResponse względem vendorowanego pinu `services/bot-core/contracts/search.openapi.yaml` (Ragger API-01) w CI, bez sieci (#53); live golden poza CI (ręcznie, `docs/demo-ragger.md`) · RAG-02, SH-05 |

### S5 — Track B: Gemini Live + ElevenLabs, przełączalny / S5

D-97 (2026-12-06): Track B ma dwóch dostawców. Wspólne i Gemini Live = kod w
repo (`TB-*`, `GL-*`). Istniejące `EB-*` zostają; **EB-08 i dalsze integracje z
UI wymagają kodu** (mint tokenu / SDK). Panelowe EB-01…07, 09–10: właściciel w
ElevenLabs — nie blokują A/H. Szczegóły: ADR 0002; Q-51…Q-55.

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| TB-01 | Przełącznik dostawcy Track B (UI + domyślne ustawienie konta; zapis `provider` w rozmowie/Langfuse) | Planned | S5 · D-97 · ADR 0002 §1 · Q-51 |
| TB-02 | Endpointy mint tokenów (Gemini ephemeral + ElevenLabs conversation/signed) — sekrety tylko serwer | Planned | S5 · TB-01 · D-61 · ADR 0002 §2 |
| TB-03 | Most narzędzi Track B → Ragger `/search` + mock-bank prepare/commit (zgoda rozmówcy, ADR 0001 §4); bez client-tools do mutacji | Planned | S5 · TB-02 · MB-02 · Q-53 |
| GL-01 | Integracja Gemini Live w UI (WSS / SDK, audio, barge-in, transkrypt) | Planned | S5 · TB-02 · Q-52 |
| GL-01a | Smoke PL + function calling (odczyt) na wybranym modelu Live | Planned | S5 · GL-01 · Q-52 |
| GL-02 | Narzędzia Gemini Live: wiedza (Ragger) i akcje (prepare → zgoda → commit) | Planned | S5 · GL-01a · TB-03 |
| GL-03 | Observability Gemini Live: Langfuse po redakcji PII (D-83), metryki koszt/latencja | Planned | S5 · GL-02 · D-22 |
| EB-01 | Nauka platformy: agent, prompt, głos PL, turn-taking, LLM hostowany | In progress | S5 · panel EL · notatki `docs/elevenlabs-track-b.md`; **do Done:** PL/TTS/LLM/region w panelu; D-97: EB to jeden z dwóch dostawców B |
| EB-02 | Konfiguracja agenta jako kod w repo (`voice/elevenlabs`, API/CLI) | Planned | S5 · EB-01 · **kod w repo** (CLI/config), nie tylko panel |
| EB-03 | Knowledge Base: te same dokumenty co w Raggerze, wgrywane ręcznie w panelu | Planned | S5 · EB-02 (Q-24) · wariant „czyste EL”; parytet Ragger: Q-53 |
| EB-04 | Prompt systemowy z intencjami P0 i zasadami (bez PIN/hasła) | Planned | S5 · EB-02, CORE-01 · panel / config |
| EB-05 | Workflows / subagenci: karty, wiedza, bezpieczeństwo, eskalacja | Planned | S5 · EB-04 · panel |
| EB-06 | Code tools: symulacja akcji banku na danych w kodzie (blokada karty, saldo) | Planned | S5 · EB-05 · wariant bez mock-banku; ścieżka z mock-bankiem: TB-03 (webhook) |
| EB-07 | System tools: koniec rozmowy, symulowane przekazanie do konsultanta | Planned | S5 · EB-05 · panel |
| EB-08 | Widget / SDK ElevenLabs jako „Zadzwoń (Track B)” + token z TB-02 (nie publiczny agent z kluczem w UI) | Planned | S5 · MIG-06 · TB-01 · TB-02 · **wymaga kodu** |
| EB-09 | Ewaluacja w ElevenLabs: kryteria sukcesu, data collection | Planned | S5 · EB-05 · panel |
| EB-10 | Testy i symulacje rozmów w ElevenLabs na scenariuszach z EVAL-01 | Planned | S5 · EB-09, EVAL-01 · panel / API EL |

### S6 — raport A vs B, potem P1 / S6

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| EVAL-03 | Metryki: task success, trafność intencji, zbędne/brakujące wywołania Raggera, latencja, koszt/min | In progress | S6 · EVAL-02 · cienki wycinek na `main` (#57): offline agregacja z raportu EVAL-02 — `task_success_rate`, `pass_count`, `fail_count` + powody fail (`--metrics` / `--summarize-report PATH`, zapis `<name>.metrics.{json,md}`, test CI). dopisane offline z pól raportu: koszt łączny, śr. liczba tur, koszt na turę. **Brak (raport EVAL-02 nie ma tych danych):** trafność intencji, wywołania Raggera, latencja, koszt/min (brak czasu rozmowy); wymaga rozszerzenia raportu o intent/latencję/wywołania Raggera z finalnego zdarzenia tury. **Harness H4 (D-107, PR feat/j-h4-eval03-harness):** `scripts/toipa_eval_harness.py` — N× macierz 1–10 + 5 scenariuszy wieloturowych; mierzy task success, trafność intencji, zbędne/brakujące wywołania Raggera (ze śladu debug), latencję p50/p95; koszt/turę tylko jako szacunek. Zweryfikowane tylko smoke offline (stub, 0 USD); **pełne N× na żywym Raggerze+LLM = właściciel** (`docs/eval/README.md`)|
| EVAL-05 | Raport A vs B: jakość, latencja, koszt, kontrola, vendor lock-in, czas budowy | Planned | S6 · EVAL-03, S5 (D-08) · zakres wariantów B (Gemini / EL): Q-55|
| CORE-17 | Ontologia produktów bankowych (trwałe `product_id`, słownik produktów dla routera/klasyfikatora); do tego czasu produkt tylko w sesji (F4) | Planned | P1 · CORE-05, CORE-08 |
| EVAL-06 | Eksperyment: Basal lokalnie vs model decyzyjny przez API | Planned | P1 · CORE-04 (D-31)|
| MIG-08 | README i mkdocs pod nowy cel | Planned | P1 · S2 |
| OPS-01 | Threat model: wyłudzenia, podszywanie się, social engineering | Done | P1 · CORE-10 · `docs/threat-model.md` + `test_ops01_threat_abuse.py` (T-01…T-03) |
| OPS-02 | Retencja i RODO transkryptów | Done | P1 · VA-08 · D-108 / Q-56 · `docs/ops-rodo-retention.md` · purge/eksport/delete |
| OPS-03 | Cykl utrzymania: `agent-toolkit update/check`, `implementation-review`, archiwizacja zmian | Planned | P1 · SH-01 |

## Czeka na właściciela

Jedno miejsce na decyzje i akceptacje, które blokują albo zamykają pracę.
Aktualizowane przy każdej zmianie statusu.

| # | Co | Gdzie | Blokuje |
|---|---|---|---|
| W-1 | Akceptacja zaktualizowanych diagramów Archify (system, Track A, Track B) | `docs/architecture/overview.html`, `track-a.html`, `track-b.html` | formalne zamknięcie SH-11; Track B po D-97 |
| W-6 | Decyzje Track B dual-provider: Q-51…Q-55 | `docs/open-questions.md`, ADR 0002 | implementację TB/GL (granulacja, model, wiedza, budżet, zakres S6) |
| W-2 | Potwierdzenie ocen wpływu i prawdopodobieństwa R-01…R-13 oraz scenariuszy zmiany S0 | `docs/testing-strategy.md`, `.agent/context/archive/s0-01-bot-core-turn/plan.md` | nic (do tego czasu mapa to szkic; głębokość testów się nie obniża) |
| W-3 | Licencja projektu: README nie deklaruje już MIT, bo w repo nie ma pliku `LICENSE` | `README.md` | publikację repo jako open source |
| W-5 | Ręczny przegląd UI w prawdziwej przeglądarce: Tab/fokus, czytnik ekranu, 360 px, reduced-motion, cele 44 px | `ui/` (`npm run dev`) | nic (testy automatyczne zielone) |
| W-4 | Aktualizacja skilla Archify 3.0.1 → 3.3.2 (bez zgody nie aktualizujemy) | `.agents/skills/archify` | nic |

## Komentarze

Najprościej: `uv run python scripts/roadmap_server.py` i przycisk „+ komentarz” na karcie. Ręcznie: dopisuj komentarze do zadań poniżej, jeden na linię, w formacie
`- **ID-ZADANIA** (data, autor): treść`. Tablica pokaże je na karcie zadania.
