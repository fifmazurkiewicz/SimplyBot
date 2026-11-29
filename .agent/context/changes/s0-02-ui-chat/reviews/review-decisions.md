# Review decisions — s0-02-ui-chat (plan-review)

Źródło: `reviews/plan-review.md`. Wszystkie: Owner = autor zmiany; Status po wdrożeniu w planie/kodzie.

| ID | Ustalenie | Decyzja | Jak |
|---|---|---|---|
| F-01 | parser: `: ping`, nieznane zdarzenia, zdarzenia po `final` | Fix now | parser pomija komentarze i nieznane `event`, iteracja kończy się na `final`; U-9 rozszerzone |
| F-02 | błąd zakładania rozmowy; 404/409 w turze | Fix now | alert + „Spróbuj ponownie” przy starcie; 404/409 → komunikat + „Nowa rozmowa”; U-11, U-12 |
| F-03 | anulowanie żądań, StrictMode, limit tury | Fix now | `AbortController` per rozmowa i per tura, sprzątanie efektu, limit 30 s (`AbortSignal.timeout`), U-6b, U-13 |
| F-04 | `disabled` zabiera fokus | Fix now | pole `readOnly` + `aria-disabled` na przycisku; fokus na „Nowa rozmowa” po końcu; U-7 |
| F-05 | `node_modules/` i zbyt szerokie `lib/`, `static/` w `.gitignore` | Fix now | `node_modules/`; `lib/`, `lib64/`, `parts/`, `var/`, `static/` zakotwiczone do roota |
| F-06 | E2E w S0 | Fix differently | ręczne E2E (bot-core + `npm run dev`) z dowodem w `evidence.md` + fixture SSE nagrany z prawdziwego bot-core; Playwright odłożony — ponowna ocena przy S3 (głos) lub przy pierwszej regresji UI↔bot-core |
| F-07 | XSS: locator, filler, echo użytkownika; reguła Biome | Fix now | U-8 obejmuje sentence, filler, title, locator, wypowiedź; `noDangerouslySetInnerHtml: error` |
| F-08 | CI: pin Node, cache, `biome ci`, timeout | Fix now | `ui/.nvmrc` 22.23.2, `setup-node` z `node-version-file`, `cache: npm`, `cache-dependency-path`, `working-directory: ui`, `timeout-minutes: 10`, `contents: read` |
| F-09 | `@testing-library/dom`, plan B dla TS 7 | Fix now | dodane 10.4.2; plan B: TypeScript 5.x, gdyby `tsc` 7 zawiódł z Vite/Biome |
| F-10 | dowód łańcucha dostaw | Fix now | drzewo zależności, skrypty instalacyjne i wynik `check_age.mjs` w `evidence.md`; `npm audit signatures` w CI |
| F-11 | limit 2000, same spacje, `ok` i `content-type` | Fix now | `maxLength=2000`, trim przed wysłaniem; klient sprawdza `response.ok` i `text/event-stream` |
| F-12 | dokumentacja | Fix now | diagramy bez zmian (UI już jest na diagramach); Graft rebuild i kanban; luka Sentry dla UI (SH-09); ten sam origin przy deployu |
| F-13 | błąd w trakcie strumienia | Fix now | częściowe zdania zostają z dopiskiem „(przerwane)”, tekst wraca do pola, alert |

# Implementation review

Źródło: `reviews/implementation-review.md` (świeży subagent, 2026-11-29, baza `dbd5a4d` + zmiany niezacommitowane).
Decyzja to propozycja recenzenta. Owner = autor zmiany. `Skip` wymaga zgody właściciela, uzasadnienia i wyzwalacza ponownej oceny.

## R-01 — fokus ginie po „Nowa rozmowa” / „Spróbuj ponownie”

- Finding: `implementation-review.md#średnie` (R-01)
- Severity: medium
- Impact: user (klawiatura, czytnik ekranu), plan fidelity (F-04)
- Decision: Fix now
- Owner: autor zmiany
- Rationale: remount przez `key` usuwa kliknięty przycisk, więc fokus spada na `body`; F-04 wymaga powrotu fokusu do pola
- Status: open
- Follow-up: nagłówek poza `<Chat key>`; fokus na pole przy `ready` po restarcie; asercje `toHaveFocus` w U-4, U-7, U-11
- Evidence: —

## R-02 — parser: F-01 niepokryte testami; nieznane zdarzenie z danymi, które nie są JSON-em, przerywa turę

- Finding: `implementation-review.md#średnie` (R-02)
- Severity: medium
- Impact: correctness (zgodność w przód z kontraktem), plan fidelity (F-01)
- Decision: Fix now
- Owner: autor zmiany
- Rationale: `JSON.parse` jest wywoływany dla każdego bloku, zanim `api.ts` odfiltruje typ zdarzenia; dyspozycja F-01 deklaruje testy, których nie ma
- Status: open
- Follow-up: parsowanie JSON tylko dla znanych zdarzeń i walidacja `text`; testy: nieznane zdarzenie (także z danymi, które nie są JSON-em), zdarzenia po `final`, `data:` bez spacji, blok bez pustej linii przy EOF
- Evidence: —

## R-03 — statusy w roadmapie niezgodne z `progress.md`

- Finding: `implementation-review.md#średnie` (R-03)
- Severity: medium
- Impact: plan fidelity
- Decision: Fix now
- Owner: autor zmiany
- Rationale: MIG-06 ma status `Ready`, a SH-12 `Planned`, choć P-1…P-6 są `Done`; według skilla rozjazd daje wynik revise
- Status: open
- Follow-up: `docs/roadmap.md` → `In progress` (po zielonym CI `Done` z ID runu), potem wygenerować `docs/roadmap-kanban.html`
- Evidence: —

## R-04 — brak `aria-busy` w logu; zdania doklejane do jednego węzła

- Finding: `implementation-review.md#niskie` (R-04)
- Severity: low
- Impact: user (czytnik ekranu)
- Decision: Fix now
- Owner: autor zmiany
- Rationale: brakuje części F-04; czytnik może ponownie odczytywać całą odpowiedź
- Status: open
- Follow-up: `aria-busy={phase === "sending"}` albo każde zdanie jako osobny `<span>`; sprawdzić ręcznie z czytnikiem
- Evidence: —

## R-05 — CRLF rozcięty między chunkami gubi zdarzenie

- Finding: `implementation-review.md#niskie` (R-05)
- Severity: low
- Impact: correctness (dziś nieaktywne, bo bot-core wysyła `\n`)
- Decision: Fix now
- Owner: autor zmiany
- Rationale: potwierdzone sondą; wystarczy mała poprawka i jeden test
- Status: open
- Follow-up: zostawić końcowe `\r` w buforze do następnego chunka; test `'…\r' | '\n…'`
- Evidence: —

## R-06 — fake timers nie są przywracane, gdy test padnie

- Finding: `implementation-review.md#niskie` (R-06)
- Severity: low
- Impact: stabilność testów
- Decision: Fix now
- Owner: autor zmiany
- Rationale: nieudana asercja w U-6b przenosi sztuczne zegary do kolejnych testów
- Status: open
- Follow-up: `afterEach(() => vi.useRealTimers())` w `src/test/setup.ts`
- Evidence: —

## R-07 — U-8 słabo sprawdza wektor `filler`

- Finding: `implementation-review.md#niskie` (R-07)
- Severity: low
- Impact: security (test scenariusza o wysokim wpływie, R-14)
- Decision: Fix now
- Owner: autor zmiany
- Rationale: asercje biegną po wyczyszczeniu frazy wypełniającej; szpieg `__xss` w jsdom nie może zawieść
- Status: open
- Follow-up: zatrzymać strumień po `filler`; asercje na `status` (dosłowny tekst, brak `img`)
- Evidence: —

## R-08 — U-12 nie pokrywa 409

- Finding: `implementation-review.md#niskie` (R-08)
- Severity: low
- Impact: correctness (F-02)
- Decision: Fix now
- Owner: autor zmiany
- Rationale: kontrakt i F-02 obejmują 404 i 409
- Status: open
- Follow-up: `it.each([404, 409])`; opcjonalnie placeholder dla `expired`
- Evidence: —

## R-09 — log nie przewija się do najnowszej wiadomości

- Finding: `implementation-review.md#niskie` (R-09)
- Severity: low
- Impact: user (dłuższa rozmowa, 360 px)
- Decision: Fix now
- Owner: autor zmiany
- Rationale: przez łańcuch `min-height` `overflow-y` nie działa; brak przewijania do nowej odpowiedzi
- Status: open
- Follow-up: `.app { height: 100dvh }`, `min-height: 0` na `.chat` i `.log`, przewinięcie ostatniej wiadomości do widoku (bez animacji przy reduced motion); sprawdzić ręcznie na 360 px
- Evidence: —

## R-10 — możliwy zduplikowany klucz React w źródłach

- Finding: `implementation-review.md#niskie` (R-10)
- Severity: low
- Impact: correctness (S1: wiele fragmentów z jednego dokumentu)
- Decision: Fix now
- Owner: autor zmiany
- Rationale: poprawka w jednej linii
- Status: open
- Follow-up: `key={`${c.doc_id}:${c.locator}`}`
- Evidence: —

## R-11 — `engines` słabsze niż w F-08

- Finding: `implementation-review.md#niskie` (R-11)
- Severity: low
- Impact: operations
- Decision: Fix now
- Owner: autor zmiany
- Rationale: `jsdom@31` wymaga `^22.22.2`
- Status: open
- Follow-up: `"node": ">=22.22.2"` w `ui/package.json`
- Evidence: —

## R-12 — luki w dokumentacji (nagrywanie fixture'ów, limit 30 s, nieużywany fixture)

- Finding: `implementation-review.md#niskie` (R-12)
- Severity: low
- Impact: operations, plan fidelity (F-03, F-06)
- Decision: Fix now
- Owner: autor zmiany
- Rationale: procedury nagrania nie da się odtworzyć; link wskazuje nieistniejącą ścieżkę; limit 30 s nieopisany
- Status: open
- Follow-up: komenda lub skrypt nagrania w `docs/development.md`; limit 30 s w `docs/usage.md` albo `docs/api-reference.md`; użyć `turn-no-evidence` w teście albo go usunąć
- Evidence: —


## Dyspozycje autora — implementation review (2026-11-29)

Wszystkie R-01…R-12: **Fix now**, status **verified** (24 testy UI, biome/tsc/build czyste):
- R-01 nagłówek poza czatem z `key`; fokus na pole po restarcie/ponowieniu, na „Nowa rozmowa” po końcu; asercje `toHaveFocus` w U-4, U-7, U-11, U-12.
- R-02 parser zwraca surowe `data`; JSON tylko dla znanych zdarzeń, `text` musi być stringiem; testy: nieznane zdarzenie z nie-JSON, zdarzenia po `final`, `data:` bez spacji, niepełny blok na końcu (`api.test.ts`, `sse.test.ts`).
- R-03 roadmapa: MIG-06/SH-12 zsynchronizowane z progress.md.
- R-04 `aria-busy` na logu podczas wysyłania. R-05 `\r` na granicy fragmentów przetrzymywany (test). R-06 `vi.useRealTimers()` w `afterEach`.
- R-07 U-8 sprawdza filler w trakcie (strumień wstrzymany) i brak `img/script` przed i po. R-08 U-12 dla 404 i 409.
- R-09 log przewija się (`height: 100dvh`, `min-height: 0`) i pokazuje najnowszą wiadomość. R-10 klucz źródła `doc_id|locator` (bez indeksu tablicy — reguła Biome `noArrayIndexKey`).
- R-11 `engines.node >= 22.22.2`. R-12 procedura nagrania fixture'ów i limit 30 s w `docs/development.md`; fixture `turn-no-evidence` użyty w U-2b.

Widok kanban (`review-decisions-kanban.html`) nie został wygenerowany — rekord Markdown jest kanoniczny; pominięte z powodu wstrzymania prac (decyzja koordynatora 2026-11-29).
