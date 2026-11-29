# Verification — core-05-router (poprawki 50bea29)

- **Date:** 2026-11-29
- **Verifier:** Claude (niezależny od implementera; tylko odczyt + tymczasowy worktree `origin/feat/s1-persona-flow` @ `50bea29`, usunięty)
- **Verdict:** **APPROVE z 3 uwagami low (bez blockerów)** — REV-01…08 zamknięte.

## Uruchomione

- `uv run --all-packages pytest services/bot-core` → **119 passed** (zgodne z deklaracją). ruff/mypy nie uruchamiane.
- Własne sondy (poza testami repo) na `FlowEngine` + `FakeBankClient` z licznikiem wywołań narzędzi oraz na `wants_abandon` / `redact_for_search`.

## Tabela

| REV | Status | Dowód |
|---|---|---|
| REV-01 | **Zamknięty** | `engine.continue_flow` sprawdza `wants_abandon` przed gałęziami `selecting_card` i `awaiting_confirmation`. Sonda, pers_marek (awaiting_confirmation): „Inne pytanie”, „nie”, „zmieniam temat”, „tak ale co innego” → `phase=cancelled`, `active=False`. Jedyne wywołanie `block_card` to `prepare` z `start_flow` (engine.py:196); `commit` nigdy. Następne „tak” → `None` (nie potwierdza porzuconego flow), więc router wraca do classify. Test repo `test_active_flow_abandon_topic_change_closes_without_commit` przechodzi, ale **nie asercjonuje braku commit** (patrz U-1). |
| REV-02 | **Zamknięty** | `turns.py`: do `_answer_from_knowledge` idzie wyłącznie `_safe_search_query(classification)` (po `redact_for_search`). `knowledge.search` ma jedno miejsce wywołania (turns.py:138); surowy `text` nie jest tam przekazywany. `None`/pusty/whitespace → `responder.clarify_search()`, bez wywołania KnowledgeClient. Testy `test_knowledge_without_search_query_clarifies_without_search` (`knowledge.queries == []`) i `test_knowledge_search_query_is_pii_redacted` (PESEL/e-mail nieobecne, `[pesel]`/`[email]` obecne) przechodzą. |
| REV-03 | **Zamknięty** | Sonda pers_lena (selecting_card): „anuluj” → `cancelled`, bez `block_card`; następne „tak” → `None`. Test `..._anuluj_in_selecting_card_...` przechodzi. |
| REV-04 | **Zamknięty** | Wspólna ścieżka z REV-02 (puste/whitespace → `None`). Brak osobnego testu na samą whitespace (U-3), logika oczywista z kodu. |
| REV-05 | **Zamknięty** | `router.continue_active_flow` po wyjątku robi `store.clear`; test drugiej tury (`..._continue_flow_exception_returns_technical_without_classify`) sprawdza store pusty i że kolejna tura trafia do knowledge. Uwaga: `_BoomEngine` w teście rzuca tylko gdy store niepusty, więc test dowodzi czyszczenia, nie samego powtarzania awarii — wystarczające. |
| REV-06 | **Zamknięty** | `persona.masking.redact_for_search` publiczne, użyte w turns. Sonda: PAN → `*1111`, e-mail → `[email]`, telefon (`600 123 456`, `+48 600-123-456`) → `[telefon]`, PESEL → `[pesel]`, NRB/IBAN → `****`, „pin to 1234” → `[ukryte]`. |
| REV-07 | **Zamknięty** | Druga faza testu abandon: po „Inne pytanie” pytanie o opłaty → cytat „3 procent”, `route=knowledge`, `knowledge.queries` niepuste. |
| REV-08 | **Zamknięty** | `review-decisions.md` zawiera dyspozycje REV-01…08 + prior IND; `progress.md`/`evidence.md`/roadmap zmienione w tym samym commicie. |

## Uwagi (low, nie blokują)

- **U-1 — testy „without_commit” nie dowodzą braku commit.** Oba testy abandon sprawdzają tylko `knowledge.queries`/tekst; nie ma asercji na wywołania banku (FakeBankClient nie loguje wywołań w teście). Mój pomiar to potwierdza (brak `commit`), ale regresja „cancel + commit” przeszłaby testy. Zalecenie: wrapper licznika `call_tool` i `assert "commit" not in phases`.
- **U-2 — redakcja PII bez imion/adresów.** „Jan Kowalski ul. Długa 5” przechodzi do Raggera bez zmian. Zgodne z zakresem ADR/REV-06 (PAN/IBAN/e-mail/telefon/PESEL); zapisz jako znane ograniczenie, jeśli D-79 obejmuje też dane osobowe wprost.
- **U-3 — heurystyka `wants_abandon` jest podciągiem fraz.** Fałszywe pozytywy są bezpieczne (anuluje, nie commituje): np. „tak ale co innego” anuluje mimo „tak”. Luki w drugą stronę: „nie chcę zastrzegać”, „wróć do menu”, „cofnij”, „zapomnij” nie anulują — trafiają do dopytania zgody (też bez commit, ale użytkownik może utknąć w pętli). Przy CORE-02 rozważyć klasyfikator zamiast listy fraz.
- Residual z oryginału bez zmian: Stub `search_query`=tekst (S0) → CORE-02 (stub dostaje surowy tekst jako `search_query`, ale teraz przechodzi redakcję).

## Addendum — verification close (2026-11-29)

Implementer (worktree cursor), dyspozycje **zaakceptowane przez koordynatora**.

| Uwaga | Dyspozycja | Dowód |
|---|---|---|
| U-1 | **Fix now → verified** | `RecordingBank.phases`; `assert "commit" not in bank.phases` w testach abandon / anuluj / frazy; deliberate commit-on-abandon → RED |
| U-2 | **Skip (accepted)** | poza zakresem REV-06/D-79; re-eval przy rozszerzeniu D-79 lub CORE-10 (`review-decisions.md` VER-U-2) |
| U-3 | **Fix now → verified** | `abandon.py`: „nie chcę zastrzegać”, „wróć do menu”, „cofnij”, „zapomnij”; `test_active_flow_abandon_phrases_close_without_commit` (4×) bez commit |

Pytest bot-core po close: **123 passed**; ruff/mypy OK. `verification.md` dodany do commita.
