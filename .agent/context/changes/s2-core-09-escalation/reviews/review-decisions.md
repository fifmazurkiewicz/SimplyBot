# Review decisions — s2-core-09-escalation

## Round 1 — implementation-review (autor)

Źródło: `reviews/implementation-review.md` (2026-11-29). Re-pass po Fix now.

### REV-001 — GET /v1/escalations bez guarda env + brak T-get-escalations-dev

- Decision: Fix now → **done**
- Status: verified
- Evidence: guard `environment in (local, test)` w `routers/escalations.py`; `test_get_escalations_only_in_dev_environments`; potwierdzone re-review 2026-11-29

### REV-002 — Fail-open eskalacji gdy escalation_store is None

- Decision: Fix now → **done**
- Status: verified
- Evidence: `TurnDeps.escalation_store` wymagany; polityka zawsze w `run_turn`; potwierdzone re-review 2026-11-29

### REV-003 — Roadmap CORE-09 Done przed approve

- Decision: Fix now → **done**
- Status: verified
- Evidence: Done po re-APPROVE; potwierdzone re-review 2026-11-29

### REV-004 — Luki pokrycia testów

- Decision: Fix now → **done**
- Status: verified
- Evidence: `test_suspicious_transaction_escalates_without_bank`; telefon + `human_agent` reason; potwierdzone re-review 2026-11-29

### REV-005 — Docstring routera

- Decision: Fix now → **done**
- Status: verified
- Evidence: komentarz CORE-09 hard interrupt w `router.py`; potwierdzone re-review 2026-11-29

---

## Round 2 — independent-review (claude)

Źródło: `reviews/independent-review.md` (2026-11-29). Dyspozycja koordynatora: Fix now (REV-01…09).
**Zaakceptowane przez koordynatora.**

### REV-01 — wyścig tur cofa eskalację (`ended=False`)

- Finding: `independent-review.md#REV-01`
- Severity: high
- Impact: correctness — rozmowa „wskrzeszona” po równoległej turze knowledge; podwójne zgłoszenia
- Decision: Fix now
- Owner: agent (cursor worktree) / koordynator
- Rationale: barge-in / równoległe tury w głosie realne; monotoniczne `ended` + idempotentne `escalate` + lock per rozmowa
- Status: verified
- Follow-up: `turns.py`, `escalation/service.py`, `conversations.py`; test `test_parallel_knowledge_and_fraud_keeps_ended`
- Evidence: `evidence.md`; 21 passed test_escalation
- Re-evaluation trigger: n/a

### REV-02 — `caller_anger` poza katalogiem / klasyfikatorem

- Finding: `independent-review.md#REV-02`
- Severity: high
- Impact: correctness — ścieżka złości martwa w produkcji
- Decision: Fix now
- Owner: agent (katalog) + codex (klasyfikator CORE-02, bez edycji `classifier.py` tutaj)
- Rationale: D-46 wymaga złości; etykieta w `docs/intents.md`; Protocol/`intent: str` OK — emisja LLM = zadanie CORE-02 dla codexa
- Status: verified (katalog); follow-up CORE-02 open
- Follow-up: `docs/intents.md`; `progress.md` § zadanie dla codexa; D2/D7
- Evidence: sekcja `caller_anger` w intents.md; test ScriptedClassifier
- Re-evaluation trigger: po podłączeniu CORE-02 OpenRouter — weryfikacja etykiety w promptcie

### REV-03 — false positive złości bez progu confidence

- Finding: `independent-review.md#REV-03`
- Severity: medium (→ major w S2 przy prawdziwym klasyfikatorze)
- Impact: user — ostra fraza + prośba o akcję kończy rozmowę
- Decision: Fix now
- Owner: agent / koordynator
- Rationale: brak pola confidence w kontrakcie `Classification`; akceptujemy: **tylko** etykieta `caller_anger` (lub `route=escalation`) kończy; ostra fraza z inną intencją nie eskaluje; próg confidence = re-eval przy CORE-02
- Status: verified
- Follow-up: D7; `test_harsh_phrase_with_action_intent_does_not_escalate`
- Evidence: evidence.md
- Re-evaluation trigger: gdy CORE-02 doda confidence

### REV-04 — kompletność redakcji PII w transkrypcie

- Finding: `independent-review.md#REV-04`
- Severity: low
- Impact: privacy — luki etykiet / brak testów PAN/NRB/IBAN/PIN; imiona poza zakresem
- Decision: Fix now
- Owner: agent
- Rationale: rozszerzone `redact_for_search` + testy parametryczne; imiona/adresy → CORE-10
- Status: verified
- Follow-up: `persona/masking.py`; `test_redact_covers_pan_nrb_iban_pin`
- Evidence: evidence.md
- Re-evaluation trigger: CORE-10 / CORE-12 (NER / admin UI)

### REV-05 — GET /v1/escalations bez auth w local/test

- Finding: `independent-review.md#REV-05`
- Severity: low
- Impact: security — pełne transkrypty w local/test bez auth (D-83)
- Decision: Fix now (dokumentacja + trigger; kod guarda już OK)
- Owner: agent
- Rationale: gate env wystarczy do S2; auth przed wdrożeniem = CORE-14; UI = CORE-12
- Status: verified
- Follow-up: D5; roadmap note
- Evidence: `test_get_escalations_only_in_dev_environments`
- Re-evaluation trigger: CORE-14 auth / CORE-12 admin UI

### REV-06 — martwy zdublowany zapis zgłoszenia

- Finding: `independent-review.md#REV-06`
- Severity: low
- Impact: maintainability — dwie ścieżki create
- Decision: Fix now
- Owner: agent
- Rationale: usunięty nieosiągalny blok `create` z `turns.py`; jedna ścieżka = `escalate`
- Status: verified
- Follow-up: `turns.py` (D10)
- Evidence: diff turns.py; re-review second pass

### REV-07 — dodatkowy classify przy aktywnym flow + fail-open

- Finding: `independent-review.md#REV-07`
- Severity: low
- Impact: operations/cost — drugi LLM call; awaria peek → flow idzie dalej
- Decision: Fix now
- Owner: agent
- Rationale: fail-open przy awarii peek (D9); test awarii; koszt LLM = re-eval przy CORE-02
- Status: verified
- Follow-up: `test_flow_peek_classifier_failure_continues_flow`
- Evidence: evidence.md
- Re-evaluation trigger: podłączenie CORE-02 (koszt/latencja peek)

### REV-08 — licznik niezrozumień: reset i flow

- Finding: `independent-review.md#REV-08`
- Severity: low
- Impact: correctness — brak regresji resetu
- Decision: Fix now
- Owner: agent
- Rationale: test resetu; tury flow nie ruszają licznika (D3)
- Status: verified
- Follow-up: `test_misunderstanding_counter_resets_after_clear_intent`
- Evidence: evidence.md

### REV-09 — proces/dokumentacja (roadmap Done, protective_lock, clear store)

- Finding: `independent-review.md#REV-09`
- Severity: low
- Impact: plan fidelity
- Decision: Fix now
- Owner: agent
- Rationale: roadmap + MB-02 note; asercja `flow_engine.store.get is None`
- Status: verified
- Follow-up: `docs/roadmap.md`; test clear store
- Evidence: evidence.md; kanban odświeżony

## REV-I01 — brak caller_anger w klasyfikatorze po integracji
- Finding: wcześniejsze zadanie CORE-02 w ../progress.md; katalog llm_classifier nie dopuszczał caller_anger
- Severity: high
- Impact: correctness
- Decision: Fix now
- Owner: agent integrujący
- Rationale: działająca polityka musi otrzymywać sygnał od rzeczywistego klasyfikatora
- Status: verified
- Follow-up: ../progress.md
- Evidence: ../evidence.md; 39 focused tests i pełna suite

## REV-I02 — rozpoznane dwa tematy po nieporozumieniach
- Finding: independent s2_review; detect_escalation traktowało wielointencyjny wybór jako kolejne niezrozumienie
- Severity: medium
- Impact: correctness
- Decision: Fix now
- Owner: agent integrujący
- Rationale: D-90 wymaga pytania o wybór tematu; R-12 medium/high (potwierdzona regresja integracji)
- Status: verified
- Follow-up: ../progress.md
- Evidence: ../evidence.md; test_clear_multiple_intents_after_two_misunderstandings_offer_choice RED przed guard, GREEN po
