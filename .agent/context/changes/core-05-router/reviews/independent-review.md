# Independent review — core-05-router (follow-up)

- **Date:** 2026-11-29
- **Reviewer:** independent subagent + dyspozycja koordynatora
- **Outcome:** REVISE → Fix now (REV-01…08)
- **Base:** `feat/s1-persona-flow` @ `48c8a70`

Dyspozycja koordynatora: REV-01 i REV-02 Fix now z czerwonymi testami;
REV-03…REV-08 Fix now, jeśli małe; VR-02 (stan flow po wyjątku) — posprzątaj.

## Acceptance (plan CORE-05)

Kryteria planowe (action→start_flow, aktywny flow, knowledge, eskalacja,
TODO CORE-02, IND-REV-02) pozostają spełnione. Poniższe findings to luki
bezpieczeństwa / UX routera ujawnione po review i verification close.

## Findings

### REV-01 — blocker — aktywnego flow nie da się przerwać ani porzucić

- **Plik:** `router.py` / `flows/engine.py` / `turns.py`
- **Wpływ:** Użytkownik w trakcie zastrzeżenia karty nie ma jawnej ścieżki
  anulowania ani zmiany tematu; „inne pytanie” / topic-change wpada w dopytanie
  zgody albo wyboru karty. ADR 0001 §4: zmiana tematu anuluje potwierdzenie
  i nie uprawnia do commit.
- **Poprawka:** Jawne anulowanie / zmiana tematu → bezpieczne zamknięcie flow
  (`cancelled`), bez `commit`; kolejna tura wraca do classify.

### REV-02 — blocker — do KnowledgeClient trafia surowy tekst

- **Plik:** `turns.py` (`_answer_from_knowledge`)
- **Wpływ:** Zapytanie idzie bez redakcji PII (ADR 0001 §3, D-79); przy braku
  `search_query` wołane jest `search("")` zamiast dopytania.
- **Poprawka:** Tylko `classification.search_query` po redakcji PII; gdy brak /
  pusty → dopytanie, **bez** wysyłki surowego tekstu użytkownika.

### REV-03 — minor — `selecting_card` ignoruje odmowę / anuluj

- **Plik:** `flows/engine.py` (`_on_select_card`)
- **Wpływ:** „anuluj” w wyborze karty → nieskończone dopytanie o last4.
- **Poprawka:** Odmowa / anulowanie w `selecting_card` zamyka flow bez commit.

### REV-04 — minor — pusty `search_query` nadal woła KnowledgeClient

- **Plik:** `turns.py`
- **Wpływ:** `search_query or ""` → `search("")` (szum / zbędne wywołanie).
- **Poprawka:** Pusty / whitespace → ta sama ścieżka dopytania co REV-02.

### REV-05 — minor — VR-02: stan flow w store po wyjątku `continue_flow`

- **Plik:** `router.py` (`continue_active_flow`)
- **Wpływ:** Po wyjątku faza zostaje aktywna → kolejne tury znowu w flow i
  powtarzalny komunikat techniczny.
- **Poprawka:** Po wyjątku `store.clear(conversation_id)` (+ test drugiej tury).

### REV-06 — minor — brak redakcji PII dedykowanej zapytaniu `/search`

- **Plik:** `persona/masking.py` (lub cienki helper)
- **Wpływ:** Maskowanie narzędzi nie eksportuje redakcji pod Ragger (PAN/IBAN/
  e-mail/telefon/PESEL w `search_query`).
- **Poprawka:** Publiczna `redact_for_search(query)` użyta w ścieżce knowledge.

### REV-07 — minor — po anulowaniu kolejna tura musi iść w classify

- **Plik:** `turns.py` / store
- **Wpływ:** Regresja: anulowanie zostawia aktywny stan → knowledge zablokowane.
- **Poprawka:** Test: anuluj → pytanie o opłaty → cytat / search.

### REV-08 — minor — dryf kontekstu zmiany (progress / decisions)

- **Plik:** `.agent/context/changes/core-05-router/*`
- **Wpływ:** `progress.md` = done mimo otwartych findingów; brak dyspozycji REV.
- **Poprawka:** `review-decisions.md` + `progress.md` + evidence po Fix now.

## Outcome

**REVISE** → po Fix now: **APPROVE** (niezależny reviewer 2026-11-29; 119 pytest,
ruff, mypy OK). Residual low: Stub `search_query`=tekst (S0) → CORE-02.
