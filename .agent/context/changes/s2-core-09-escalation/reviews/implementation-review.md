# Implementation review — s2-core-09-escalation (CORE-09)

- **Date:** 2026-11-29
- **Reviewer:** niezależny subagent `implementation-review` (sesja bez edycji kodu produktu)
- **Worktree / branch:** `/Users/Filip/dev/SimplyBot/.worktrees/cursor`, `feat/s2-escalation`
- **Base (deklarowana):** `origin/feat/s1-persona-flow` (PR także vs `main`)
- **Zakres:** `escalation/*`, hook `turns.py`, `conversations.py` (transcript + licznik), `routers/escalations.py`, `main.py`, `responder.py` (clarify/escalation), `tests/test_escalation.py`, docs (roadmap, api-reference)
- **Poza zakresem:** UI admina (CORE-12), A-26/`protective_lock` (MB-02), Langfuse, zmiany produkcyjne auth (CORE-14)
- **Graft:** niedostępny → orientacja przez pliki kontekstu zmiany i `rg`
- **Ograniczenie weryfikacji:** w tej sesji nie uruchamiano ponownie pytest/ruff/mypy (ograniczenie środowiska recenzenta); wyniki 128/ruff/mypy traktowane jako twierdzenie `evidence.md`. Brak świeżego `git diff` względem merge-base — ocena na podstawie plików w worktree i kryteriów planu.

## Outcome: **REVISE**

Happy-path CORE-09 (fraud bez banku, anger/route=escalation, 2× unclear, interrupt bez commit, ticket + redakcja, GET) jest zaimplementowany spójnie z D1–D6 i pokryty pięcioma testami behawioralnymi. Blokują approve: luka w teście nadużycia GET (high-impact z planu), fail-open polityki przy `escalation_store is None`, oraz przedwczesne **Done** na roadmapie przed zamknięciem review.

## Plan coverage / acceptance criteria

| Kryterium | Status | Dowód |
|---|---|---|
| Fraud intents → natychmiastowa eskalacja **bez** tooli bankowych | OK (ścieżka `create_app`) | `policy.FRAUD_INTENTS` + `turns` przed `dispatch`; `test_fraud_escalates_immediately_without_bank_actions` (`bank.tools == []`) |
| `caller_anger` / `route=escalation` → end + ticket | OK | `ANGER_INTENTS` + `route == "escalation"`; testy anger + human_agent (PII / router) |
| unclear: max 2 dopytania, potem `reason=misunderstanding` | OK | `MAX_MISUNDERSTANDINGS=2`; licznik przed eskalacją; `test_two_misunderstandings_then_escalate` |
| Aktywny flow przerwany bez commit | OK | `is_hard_interrupt` + `flow_engine.store.clear`; `test_escalation_interrupts_active_flow_without_commit` |
| Ticket: reason, summary, transcript z redakcją PII | OK | `EscalationStore.create` + `redact_utterance`→`redact_for_search`; test PII |
| `GET /v1/escalations` (dev) | Częściowo | Endpoint istnieje i jest dokumentowany jako dev/test; **brak jawnego guarda env + brak T-get-escalations-dev** → REV-001 |
| `classifier.py` NOT edited | OK (inspekcja treści) | Stub-only; brak importów/logiki CORE-09; bez `git diff` vs base — ograniczenie ujawnione |
| Testy behawioralne + 128 green + ruff/mypy | Twierdzenie autora | `evidence.md`; nie re-run w tej sesji |

## Findings

### Blocker

Brak.

### Major

**REV-001 — Brak testu / jawnej kontroli env dla `GET /v1/escalations` (T-get-escalations-dev).**  
Plan risk: wpływ wysoki (odczyt zgłoszeń z transkryptem). Router `routers/escalations.py` zawsze montowany w `main.py` bez sprawdzenia `settings.environment`. Ograniczenie opiera się wyłącznie na `check_startup` (brak startu w `production`, D-83) — defense-in-depth i wymagany test behawioralny z tabeli ryzyk planu **nie istnieją**.  
*Wpływ:* security/privacy / plan fidelity (high-impact abuse).  
*Fix:* (a) odmowa 404/403 gdy `environment` poza `local`/`test` **albo** montaż routera tylko w local/test; (b) test `T-get-escalations-dev` asercujący odmowę poza local/test (lub równoważny kontrakt przy `check_startup`); zaktualizować `evidence.md`.

**REV-002 — Polityka eskalacji (w tym fraud) jest fail-open gdy `escalation_store is None`.**  
W `turns.py` cały blok `detect_escalation` / hard-interrupt zależy od `deps.escalation_store is not None`. Bez store: fraud z `route=action` idzie do `router.dispatch` → start flow / narzędzia bankowe; unclear nie liczy dopytań. `create_app` zawsze ustawia store, ale `TurnDeps.escalation_store` jest opcjonalne, a testy unit `run_turn` budują deps bez store.  
*Wpływ:* correctness / safety (wysoki przy złej konfiguracji lub przyszłym wywołaniu bez store).  
*Fix:* rozdzielić politykę sygnałów od persystencji — twarde sygnały (fraud/anger/`route=escalation`) egzekwować zawsze (koniec rozmowy + clear flow); brak store = log + eskalacja bez ticketu **albo** `escalation_store` wymagane w `TurnDeps` używanym przez aplikację. Dodać test regresji: deps bez store + fraud → brak bank tools / end.

**REV-003 — Roadmap CORE-09 = Done przed approve implementation-review.**  
`docs/roadmap.md` i pochodny kanban oznaczają CORE-09 Done, podczas gdy `progress.md` = „awaiting implementation-review”, a ten review kończy się REVISE.  
*Wpływ:* plan fidelity (fałszywy sygnał merge-ready).  
*Fix:* status `In progress` do czasu APPROVE + verified dispositions; potem Done i regeneracja kanbana.

### Minor

**REV-004 — Lukę pokrycia: `suspicious_transaction`, telefon w transkrypcie, ticket dla `human_agent`.**  
Fraud set ma dwa intent; test tylko `fraud_report`. PII test: PESEL/email, nie telefon (`redact_for_search` go maskuje). `human_agent` w teście PII nie asercuje `reason == "human_agent"`.  
*Fix:* dopisać wąskie asercje (parametr fraud intents; telefon; reason).

**REV-005 — Dryf dokumentacji routera CORE-05.**  
`router.py` nadal: „Aktywny flow ma pierwszeństwo przed nową klasyfikacją”. `turns.py` najpierw peek + hard interrupt (D4).  
*Fix:* zaktualizować docstring / komentarz (pierwszeństwo flow **z wyjątkiem** twardych sygnałów CORE-09).

### Info

- A-26 / protective_lock celowo poza zakresem (D1 → MB-02); zgodne z frame.
- Redakcja reużywa `redact_for_search` (D6) — spójne z CORE-05; imiona/adresy nadal poza silnikiem (jak wcześniejszy Skip REV-06).
- `unclear` podczas aktywnego flow **nie** jest hard-interrupt — kontynuacja flow; przy `awaiting_confirmation` gibberish → clarify consent (bez commit). Świadome względem D4.
- Ścieżka `turns.py` 130–142 (ticket po `dispatch` escalation) jest praktycznie martwa, gdy store jest ustawiony (`detect_escalation` przejmuje `route=escalation` wcześniej) — nieszkodliwe, ewentualnie uprościć później.
- Peek `classify` na każdej turze aktywnego flow: zamierzony koszt pod hard interrupt; ryzyko false-positive eskalacji rośnie z CORE-02.

## Security / privacy

- Transkrypt zgłoszenia budowany z już zredagowanych tur — dobra ścieżka PII dla PESEL/email/telefon/PAN/IBAN.
- `GET /v1/escalations` bez auth zwraca pełną listę ticketów (treść rozmów po redakcji) — akceptowalne tylko jako lokalny podgląd; patrz REV-001.
- Production obecnie nie startuje bez CORE-14 — łagodzi REV-001, nie zastępuje guarda/testu.
- Classifier nadal dostaje surowy tekst (jak wcześniej); ticket/summary nie powielają surowego PII.

## Regresje vs CORE-05 / CORE-06

- Knowledge podczas aktywnego flow nadal przegrywa z flow (peek nie przerywa na knowledge) — OK.
- Commit tylko po affirm w silniku; hard interrupt clear bez commit — pokryte testem RecordingBank.
- Meta/escalation bez Raggera zachowane (`test_escalation_route_ends_safely_without_knowledge_search`).
- `conversation.ended` + 409 po eskalacji — OK.

## Conventions

- Dataclass store + FastAPI router jak ConversationStore / personas — OK.
- Brak nowych zależności — OK.
- `classifier.py` nietknięty (inspekcja) — OK względem frame.
- Docs API zaktualizowane — OK; roadmap przedwcześnie Done — REV-003.

## Test evidence (ta sesja)

| Check | Result |
|---|---|
| Statyczna ocena AC + ryzyka planu | wykonana |
| `pytest` / ruff / mypy | **nie uruchomione tutaj**; `evidence.md`: 128 passed, ruff/mypy OK, deliberate fraud RED→GREEN |
| Graft | niedostępny |

## Outcome detail

**REVISE** — zamknąć **REV-001** i **REV-002** przed approve (must-fix). **REV-003** w tym samym przebiegu (plan fidelity). REV-004/005 zalecane. Po poprawkach: ponowny implementation-review, dyspozycje → `verified`, dopiero wtedy roadmap Done.

---

## Re-review (po Fix now REV-001…005) — 2026-11-29

- **Reviewer:** niezależny re-pass (bez edycji kodu produktu); worktree `.worktrees/cursor`, `feat/s2-escalation`
- **Weryfikacja autora (przyjęta):** 130 pytest bot-core green; ruff/mypy OK (nie re-run w tej sesji)

| Finding | Status | Dowód w kodzie |
|---|---|---|
| REV-001 | zamknięty | guard `environment in (local, test)` → 404; `test_get_escalations_only_in_dev_environments` |
| REV-002 | zamknięty | `TurnDeps.escalation_store: EscalationStore` wymagany; polityka zawsze (bez `if store is not None`) |
| REV-003 | zamknięty | `docs/roadmap.md` CORE-09 = **In progress** (Done dopiero po APPROVE) |
| REV-004 | zamknięty | `suspicious_transaction` test; telefon + `reason == human_agent` w PII |
| REV-005 | zamknięty | docstring `router.py`: wyjątek hard interrupt CORE-09 |

**Outcome: APPROVE** — majory i minory z Fix now mają dowód w worktree; brak nowych blockerów.
