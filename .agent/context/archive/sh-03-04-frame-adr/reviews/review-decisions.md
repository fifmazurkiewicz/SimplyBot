# Review decisions — sh-03-04-frame-adr

Źródło: `reviews/implementation-review.md` (2026-11-29, świeży subagent).
Decyzje są propozycją recenzenta; autor/właściciel ustala ostateczną dyspozycję. Skip wymaga akceptacji właściciela.

## REV-001 — Potwierdzenie egzekwowane tylko obecnością `confirmation_id`

- Finding: `implementation-review.md#f-01` (F-01)
- Severity: high
- Impact: security/privacy, correctness
- Decision: Fix now
- Owner: autor zmiany (decyzja), właściciel projektu (akceptacja)
- Rationale: `commit` tylko z maszyny stanów po zgodzie w kolejnej turze i pełnym wypowiedzeniu pytania; `confirmation_id` poza promptem; narzędzia LLM tylko w trasie `action`
- Status: verified
- Follow-up: progress.md P-6
- Evidence: ADR §4, D-80, actions.md; re-review
- Re-evaluation trigger: n/d (wymagany tylko przy Skip)

## REV-002 — Niepewny wynik `commit` po timeoucie; akcje wieloobiektowe

- Finding: `implementation-review.md#f-02` (F-02)
- Severity: medium
- Impact: correctness, user
- Decision: Fix now
- Owner: autor zmiany (decyzja), właściciel projektu (akceptacja)
- Rationale: niepewny wynik → `GET /v1/confirmations/{id}`, bez ponawiania; idempotencja wyjaśniona; akcje złożone atomowo
- Status: verified
- Follow-up: progress.md P-6
- Evidence: ADR §4, §5; re-review
- Re-evaluation trigger: n/d (wymagany tylko przy Skip)

## REV-003 — `summary` z mock-banku łamie granicę dialogu

- Finding: `implementation-review.md#f-03` (F-03)
- Severity: medium
- Impact: correctness, plan fidelity
- Decision: Fix now
- Owner: autor zmiany (decyzja), właściciel projektu (akceptacja)
- Rationale: mock-bank zwraca strukturalny `effect`, zdanie renderuje bot-core
- Status: verified
- Follow-up: progress.md P-6
- Evidence: ADR §1, §4; re-review
- Re-evaluation trigger: n/d (wymagany tylko przy Skip)

## REV-004 — Brak uwierzytelnienia i własności rozmowy na wejściu bot-core

- Finding: `implementation-review.md#f-04` (F-04)
- Severity: medium
- Impact: security/privacy
- Decision: Fix now
- Owner: autor zmiany (decyzja), właściciel projektu (akceptacja)
- Rationale: sesja konta wymagana, rozmowa przypisana do konta, gateway z tokenem i przekazaną sesją
- Status: verified
- Follow-up: progress.md P-6
- Evidence: ADR §2, D-83, S-10; re-review
- Re-evaluation trigger: n/d (wymagany tylko przy Skip)

## REV-005 — Granica prywatności Langfuse/Sentry/transkryptów/nagrań

- Finding: `implementation-review.md#f-05` (F-05)
- Severity: medium
- Impact: security/privacy
- Decision: Fix now
- Owner: autor zmiany (decyzja), właściciel projektu (akceptacja)
- Rationale: wiersze Langfuse/Sentry/magazyn w tabeli granic; zasada redakcji PII i dyktowanego numeru karty; nagrania jawnie niezredagowane (OPS-02)
- Status: verified
- Follow-up: progress.md P-6
- Evidence: ADR §1, D-83; re-review
- Re-evaluation trigger: n/d (wymagany tylko przy Skip)

## REV-006 — Reguła wołania Raggera niejednoznaczna; D-04 sprzeczne z D-44/D-58

- Finding: `implementation-review.md#f-06` (F-06)
- Severity: medium
- Impact: correctness, plan fidelity
- Decision: Fix now
- Owner: autor zmiany (decyzja), właściciel projektu (akceptacja)
- Rationale: D-04 oznaczona jako doprecyzowana; propozycja D-84: `meta`/`escalation` bez Raggera — czeka na właściciela
- Status: verified
- Follow-up: —
- Evidence: właściciel 2026-11-29: meta/eskalacja bez Raggera → D-84 Przyjęta
- Re-evaluation trigger: n/d (wymagany tylko przy Skip)

## REV-007 — `docs/actions.md` sprzeczny z ADR §4 / D-80

- Finding: `implementation-review.md#f-07` (F-07)
- Severity: medium
- Impact: plan fidelity
- Decision: Fix now
- Owner: autor zmiany (decyzja), właściciel projektu (akceptacja)
- Rationale: przepływ w actions.md przepisany na prepare/commit, nieprzezroczyste `card_ref`, `X-Persona-Id` = `customers.id`, tabela `confirmations`
- Status: verified
- Follow-up: progress.md P-6
- Evidence: docs/actions.md; re-review
- Re-evaluation trigger: n/d (wymagany tylko przy Skip)

## REV-008 — Harmonogram Raggera (klucze/grupy P1) nieuzgodniony w roadmapie

- Finding: `implementation-review.md#f-08` (F-08)
- Severity: medium
- Impact: plan fidelity, operations
- Decision: Fix now
- Owner: autor zmiany (decyzja), właściciel projektu (akceptacja)
- Rationale: rozbieżność oznaczona przy RAG-02/RAG-03; wybór wariantu (Ragger przesuwa AUTH-06 do MVP albo SimplyBot startuje na fake/koncie technicznym) należy do właściciela
- Status: verified
- Follow-up: —
- Evidence: właściciel 2026-11-29: MVP na FakeKnowledgeClient → D-85; RAG-02 przeniesione do P1, RAG-03 scalone
- Re-evaluation trigger: n/d (wymagany tylko przy Skip)

## REV-009 — Praca na `main` zamiast `rebuild/bank-voicebot` przed P-8

- Finding: `implementation-review.md#f-09` (F-09)
- Severity: medium
- Impact: operations
- Decision: Fix now
- Owner: autor zmiany (decyzja), właściciel projektu (akceptacja)
- Rationale: przełączono na `rebuild/bank-voicebot` (ten sam commit co `main`); commit po ścieżkach
- Status: verified
- Follow-up: progress.md P-6
- Evidence: git branch --show-current; re-review
- Re-evaluation trigger: n/d (wymagany tylko przy Skip)

## REV-010 — ADR §6 zmienia D-18; porty nieoznaczone jako propozycje

- Finding: `implementation-review.md#f-10` (F-10)
- Severity: low
- Impact: plan fidelity
- Decision: Fix now
- Owner: autor zmiany (decyzja), właściciel projektu (akceptacja)
- Rationale: D-82 dla `voice/gateway` i portów, oznaczone [propozycja]
- Status: verified
- Follow-up: progress.md P-6
- Evidence: ADR §6, D-82; re-review
- Re-evaluation trigger: n/d (wymagany tylko przy Skip)

## REV-011 — Pozostałe nieaktualne stwierdzenia w vision/roadmap

- Finding: `implementation-review.md#f-11` (F-11)
- Severity: low
- Impact: plan fidelity
- Decision: Fix now
- Owner: autor zmiany (decyzja), właściciel projektu (akceptacja)
- Rationale: poprawione: roadmap „równolegle”, vision `search_knowledge`, D-02, D-05; konsekwencje ADR przy SH-07, SH-10, CORE-02, CORE-06, CORE-08, MB-01
- Status: verified
- Follow-up: progress.md P-6
- Evidence: vision.md, roadmap.md; re-review
- Re-evaluation trigger: n/d (wymagany tylko przy Skip)

## REV-012 — Kryteria sukcesu: luki i obserwowalność

- Finding: `implementation-review.md#f-12` (F-12)
- Severity: low
- Impact: plan fidelity
- Decision: Fix now
- Owner: autor zmiany (decyzja), właściciel projektu (akceptacja)
- Rationale: S-1 z definicją „przechodzi”, S-2 źródła, dodane S-9…S-11
- Status: verified
- Follow-up: progress.md P-6
- Evidence: frame.md; re-review
- Re-evaluation trigger: n/d (wymagany tylko przy Skip)

## REV-013 — Semantyka timeoutów

- Finding: `implementation-review.md#f-13` (F-13)
- Severity: low
- Impact: correctness, user
- Decision: Fix now
- Owner: autor zmiany (decyzja), właściciel projektu (akceptacja)
- Rationale: punkty odniesienia timeoutów; timeout klasyfikacji poza licznikiem niezrozumień
- Status: verified
- Follow-up: progress.md P-6
- Evidence: ADR §5; re-review
- Re-evaluation trigger: n/d (wymagany tylko przy Skip)

## REV-014 — Nieścisłości `research.md` względem Raggera (Q-26, API-09, D-19)

- Finding: `implementation-review.md#f-14` (F-14)
- Severity: low
- Impact: plan fidelity
- Decision: Fix now
- Owner: autor zmiany (decyzja), właściciel projektu (akceptacja)
- Rationale: Q-26, API-09 i grupy/ACL w P1 poprawione
- Status: verified
- Follow-up: progress.md P-6
- Evidence: research.md; re-review
- Re-evaluation trigger: n/d (wymagany tylko przy Skip)

## REV-015 — Dryf diagramu Archify odłożony bez zadania

- Finding: `implementation-review.md#f-15` (F-15)
- Severity: low
- Impact: plan fidelity
- Decision: Fix now
- Owner: autor zmiany (decyzja), właściciel projektu (akceptacja)
- Rationale: zadanie SH-11 w roadmapie
- Status: verified
- Follow-up: progress.md P-6
- Evidence: roadmap SH-11; re-review
- Re-evaluation trigger: n/d (wymagany tylko przy Skip)

# Runda 2

## REV-016 — Rekordy kanoniczne nie nadążają za poprawkami (S-1…S-11, D-82…D-84)

- Finding: `implementation-review.md#n-1` (Runda 2, N-1)
- Severity: medium
- Impact: plan fidelity
- Decision: Fix now
- Owner: autor zmiany (decyzja), właściciel projektu (akceptacja)
- Rationale: poprawka spójności dokumentów, bez zmiany decyzji
- Status: verified
- Follow-up: progress.md P-6
- Evidence: plan/progress/decisions/vision/roadmap: zakresy S-1…S-11, D-76…D-84; weryfikacja rg 2026-11-29
- Re-evaluation trigger: n/d (wymagany tylko przy Skip)

## REV-017 — D-04 wskazuje D-79 zamiast D-84; legenda statusów nieaktualna

- Finding: `implementation-review.md#n-2` (Runda 2, N-2)
- Severity: low
- Impact: plan fidelity
- Decision: Fix now
- Owner: autor zmiany (decyzja), właściciel projektu (akceptacja)
- Rationale: poprawka spójności dokumentów, bez zmiany decyzji
- Status: verified
- Follow-up: progress.md P-6
- Evidence: D-04 → D-58 i D-84; legenda statusów rozszerzona; weryfikacja rg 2026-11-29
- Re-evaluation trigger: n/d (wymagany tylko przy Skip)

## REV-018 — Tabela A-26/A-27 bez narzędzia złożonego; forma grzecznościowa bez źródła

- Finding: `implementation-review.md#n-3` (Runda 2, N-3)
- Severity: low
- Impact: correctness, plan fidelity
- Decision: Fix now
- Owner: autor zmiany (decyzja), właściciel projektu (akceptacja)
- Rationale: poprawka spójności dokumentów, bez zmiany decyzji
- Status: verified
- Follow-up: progress.md P-6
- Evidence: A-26/A-27 → `protective_lock`; forma neutralna „Czy mam to zrobić?” w ADR i actions.md; weryfikacja rg 2026-11-29
- Re-evaluation trigger: n/d (wymagany tylko przy Skip)

## REV-019 — Uwierzytelnienie „zawsze” vs „poza localhost”; właściciel magazynu rozmów; CORE-08 (P1)

- Finding: `implementation-review.md#n-4` (Runda 2, N-4)
- Severity: low
- Impact: security/privacy, correctness
- Decision: Fix now
- Owner: autor zmiany (decyzja), właściciel projektu (akceptacja)
- Rationale: poprawka spójności dokumentów, bez zmiany decyzji
- Status: verified
- Follow-up: progress.md P-6
- Evidence: ADR: jawny tryb deweloperski do CORE-14; magazyn rozmów w bot-core; CORE-08 jako MVP; weryfikacja rg 2026-11-29
- Re-evaluation trigger: n/d (wymagany tylko przy Skip)
