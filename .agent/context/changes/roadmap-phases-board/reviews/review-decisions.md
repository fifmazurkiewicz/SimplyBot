# Review decisions: roadmap-phases-board

## REV-001 — fałszywy sukces zapisu po błędzie POST

- Finding: `implementation-review.md` runda 1 / H1
- Severity: high
- Impact: correctness
- Decision: Fix now
- Owner: cursor
- Rationale: 400 nie może przełączać na localStorage ani oznaczać zapisu.
- Status: verified
- Follow-up: `docs/roadmap-phases.html` `doPersist`
- Evidence: `evidence.md`
- Re-evaluation trigger: n/d

## REV-002 — pierwsze otwarcie file:// bez danych

- Finding: runda 1 / H2
- Severity: high
- Impact: user
- Decision: Fix now
- Owner: cursor
- Rationale: spec wymaga trybu pliku.
- Status: verified
- Follow-up: osadzony JSON `#embedded-phases`
- Evidence: headless Chrome `file://` w `evidence.md`
- Re-evaluation trigger: n/d

## REV-003 — link powrotny do kanbanu

- Finding: runda 1 / M1
- Severity: medium
- Impact: user
- Decision: Fix now
- Owner: cursor
- Rationale: serwer musi serwować `roadmap-kanban.html`.
- Status: verified
- Follow-up: `GET /roadmap-kanban.html`
- Evidence: live HTTP w `evidence.md`
- Re-evaluation trigger: n/d

## REV-004 — limit rozmiaru i schemat POST /phases

- Finding: runda 1 / M2, M3
- Severity: medium
- Impact: security/correctness
- Decision: Fix now
- Owner: cursor
- Rationale: zapis kanonicznego JSON wymaga limitu i schematu briefu.
- Status: verified
- Follow-up: `validate_phases`, Content-Length
- Evidence: testy w `datasets/tests/test_roadmap_phases_server.py`
- Re-evaluation trigger: n/d

## REV-005 — zły `proposed_by` bez testu

- Finding: `implementation-review.md` runda 2 / L1
- Severity: low
- Impact: correctness
- Decision: Fix now
- Owner: cursor
- Rationale: RP-01 wymaga, żeby zły schemat nie nadpisał pliku.
- Status: verified
- Follow-up: `test_post_phases_rejects_invalid_proposed_by`
- Evidence: `pytest` 16 passed
- Re-evaluation trigger: n/d

## REV-006 — brak testu boardu Raggera

- Finding: `implementation-review.md` runda 2 / L2
- Severity: low
- Impact: correctness
- Decision: Fix now
- Owner: cursor
- Rationale: ta sama strona i walidacja mają obsłużyć zależność `SB-…` na boardzie Raggera.
- Status: verified
- Follow-up: `test_post_phases_accepts_ragger_board_with_simplybot_dep`
- Evidence: `pytest` 16 passed
- Re-evaluation trigger: n/d

## REV-007 — stary localStorage przy file://

- Finding: `implementation-review.md` runda 2 / L3 oraz runda 3 / M1
- Severity: medium
- Impact: user
- Decision: Fix now
- Owner: cursor
- Rationale: po podmianie danych `file://` ma pokazać scalony board, ale lokalny zapis i import muszą przetrwać przeładowanie.
- Status: verified
- Follow-up: `loadData` używa flagi `roadmap-phases-json-local`
- Evidence: Chrome `file://` + CDP w `evidence.md` (stary wpis bez flagi vs import z flagą)
- Re-evaluation trigger: n/d

## REV-008 — osadzony JSON przy porcie do Raggera

- Finding: `implementation-review.md` runda 2 / L4
- Severity: low
- Impact: plan fidelity
- Decision: Record as lesson
- Owner: cursor
- Rationale: logika HTML jest przenośna; podmiana `#embedded-phases` należy do późniejszego portu z `ragger-merged.json`, nie do tej zmiany SimplyBot.
- Status: accepted
- Follow-up: przy porcie wkleić `ragger-merged.json` także do `#embedded-phases`
- Evidence: `implementation-review.md` runda 2
- Re-evaluation trigger: start portu strony do repo Raggera

## REV-009 — flaga lokalnego zapisu w file://

- Finding: `implementation-review.md` runda 3 / L1
- Severity: low
- Impact: user
- Decision: Record as lesson
- Owner: cursor
- Rationale: po lokalnej edycji `file://` ma zachować pracę użytkownika; kanoniczny odczyt nowej wysyłki to HTTP z `docs/roadmap-phases.json`.
- Status: accepted
- Follow-up: przy kolejnej podmianie danych w trybie pliku wyczyścić `roadmap-phases-json` i `roadmap-phases-json-local` albo dodać przywracanie z pliku
- Evidence: `implementation-review.md` runda 3
- Re-evaluation trigger: kolejna podmiana `docs/roadmap-phases.json` używana głównie przez `file://`

## REV-010 — ukryta kolumna Won't do nie może połykać kart

- Finding: `implementation-review.md` runda 4 / M1
- Severity: medium
- Impact: user
- Decision: Fix now
- Owner: cursor
- Rationale: filtr widoku nie może przenosić karty do niewidocznej kolumny.
- Status: verified
- Follow-up: `visibleCols()` w `movePhase`
- Evidence: CDP w `evidence.md` — przy ukryciu karta zostaje w F3
- Re-evaluation trigger: n/d

## REV-011 — lokalna zmiana order poza zakresem

- Finding: `implementation-review.md` runda 4 / M2
- Severity: medium
- Impact: plan fidelity
- Decision: Fix now
- Owner: cursor
- Rationale: commit Won't do nie powinien zawierać wcześniejszego przestawienia kart.
- Status: verified
- Follow-up: `docs/roadmap-phases.json` przywrócony do HEAD
- Evidence: `git status` bez zmian w JSON
- Re-evaluation trigger: n/d
