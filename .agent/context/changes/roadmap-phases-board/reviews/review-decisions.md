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

## REV-012 — cele dotykowe przycisków ruchu 32 px

- Finding: `implementation-review.md` runda 5 / L1
- Severity: low
- Impact: user
- Decision: Fix now
- Owner: cursor
- Rationale: małe ikony mogą zostać, ale obszar trafienia ma zostać przy 44 px, zwłaszcza gdy `hover:none` pokazuje przyciski zawsze.
- Status: verified
- Follow-up: `.iconbtn` `min-width`/`min-height` 44 px
- Evidence: CDP `min-height` 44 px w `evidence.md`
- Re-evaluation trigger: n/d

## REV-013 — zwinięcie Won't do chowało agenta, priorytet i rozmiar

- Finding: `implementation-review.md` runda 5 / L2
- Severity: low
- Impact: user
- Decision: Fix now
- Owner: cursor
- Rationale: twarz Won't do ma zostać samym tytułem, ale szczegóły muszą nadal pokazywać agenta, priorytet i rozmiar.
- Status: verified
- Follow-up: `openDetail` pokazuje `agent · priority · size`
- Evidence: CDP szczegółów Won't do w `evidence.md`
- Re-evaluation trigger: n/d

## REV-014 — licznik zależności bez etykiety dla czytnika

- Finding: `implementation-review.md` runda 5 / L3
- Severity: low
- Impact: user
- Decision: Fix now
- Owner: cursor
- Rationale: `🔗 N` na twarzy karty musi mieć czytelną nazwę liczby zależności.
- Status: verified
- Follow-up: `role="img"` i `aria-label` na `.linkn`
- Evidence: CDP `1 zależność` / `3 zależności` w `evidence.md`
- Re-evaluation trigger: n/d

## REV-015 — „więcej” bez pierścienia fokusu strony

- Finding: `implementation-review.md` runda 5 / L4
- Severity: low
- Impact: user
- Decision: Fix now
- Owner: cursor
- Rationale: nowa kontrolka kolumny ma ten sam widoczny fokus co pozostałe przyciski.
- Status: verified
- Follow-up: `.col summary:focus-visible`
- Evidence: odczyt CSS w `docs/roadmap-phases.html`
- Re-evaluation trigger: n/d

## REV-016 — zapis pustego opisu bez komunikatu

- Finding: `implementation-review.md` runda 6 / L1
- Severity: low
- Impact: user
- Decision: Fix now
- Owner: cursor
- Rationale: formularz ma wymagać obu opisów i pokazać, dlaczego zapis nie przeszedł.
- Status: verified
- Follow-up: `setCustomValidity` i `reportValidity` w handlerze zapisu
- Evidence: CDP `Podaj opis biznesowy.` w `evidence.md`
- Re-evaluation trigger: n/d

## REV-017 — import JSON omijał niepuste opisy

- Finding: `implementation-review.md` runda 6 / L2
- Severity: low
- Impact: correctness
- Decision: Fix now
- Owner: cursor
- Rationale: import nie może wstawić karty, której POST i tak by nie zapisał.
- Status: verified
- Follow-up: sprawdzenie `business`/`technical` przed podmianą `data`
- Evidence: CDP importu w `evidence.md`
- Re-evaluation trigger: n/d

## REV-018 — stary komunikat walidacji blokował kolejny zapis

- Finding: `implementation-review.md` runda 6 / M1
- Severity: medium
- Impact: user
- Decision: Fix now
- Owner: cursor
- Rationale: po Anuluj kolejne otwarcie formularza musi pozwolić zapisać poprawną kartę.
- Status: verified
- Follow-up: `openEdit` czyści `setCustomValidity`
- Evidence: CDP Anuluj → ponowne otwarcie → zapis w `evidence.md`
- Re-evaluation trigger: n/d

## REV-019 — grupa filtrów nazwana tylko Won't do

- Finding: `implementation-review.md` runda 7 / L1
- Severity: low
- Impact: user
- Decision: Fix now
- Owner: cursor
- Rationale: grupa zawiera też filtr zaakceptowanych, więc nazwa musi obejmować oba przyciski.
- Status: verified
- Follow-up: `aria-label="Filtr kolumn"`
- Evidence: CDP w `evidence.md`
- Re-evaluation trigger: n/d

## REV-020 — Accepted poza rangą ostrzeżeń faz

- Finding: `implementation-review.md` runda 7 / L2
- Severity: low
- Impact: user
- Decision: Fix now
- Owner: cursor
- Rationale: Accepted nie jest późniejszą fazą F1–F3, więc zależność tam nie powinna dawać ostrzeżenia „późniejsza faza”.
- Status: verified
- Follow-up: `depWarning` pomija zależności w `accepted`
- Evidence: odczyt `docs/roadmap-phases.html`
- Re-evaluation trigger: n/d

## REV-021 — import JSON nie sprawdzał from_phase

- Finding: `implementation-review.md` runda 7 / L3
- Severity: low
- Impact: correctness
- Decision: Fix now
- Owner: cursor
- Rationale: import nie może wstawić karty, której POST i tak by nie zapisał.
- Status: verified
- Follow-up: sprawdzenie `phase` i `from_phase` przed podmianą `data`
- Evidence: CDP importu `from_phase=done` w `evidence.md`
- Re-evaluation trigger: n/d

## REV-022 — drop na boardzie dopasowywał kolumnę tylko po X

- Finding: `implementation-review.md` runda 8 / L1
- Severity: low
- Impact: correctness
- Decision: Fix now
- Owner: cursor
- Rationale: przy układzie jednokolumnowym sam `clientX` mógł przypisać kartę do złej fazy.
- Status: verified
- Follow-up: `find` wymaga też `clientY` w prostokącie kolumny
- Evidence: odczyt `docs/roadmap-phases.html`
- Re-evaluation trigger: n/d

## REV-023 — brak osobnego dowodu dropu na nagłówek

- Finding: `implementation-review.md` runda 8 / L2
- Severity: low
- Impact: user
- Decision: Fix now
- Owner: cursor
- Rationale: przed poprawką drop nie padał właśnie na nagłówku kolumny.
- Status: verified
- Follow-up: CDP drop na `h2` Accepted
- Evidence: `evidence.md` sekcja P0 drag&drop
- Re-evaluation trigger: n/d

## REV-024 — znaczek decyzji słabo kontrastuje w ciemnym motywie

- Finding: `implementation-review.md` runda 9 / L1
- Severity: low
- Impact: user
- Decision: Fix now
- Owner: cursor
- Rationale: mały zielony tekst na ciemnej karcie musi zostać czytelny.
- Status: verified
- Follow-up: jaśniejszy `.chip.ok` przy `prefers-color-scheme: dark`
- Evidence: odczyt CSS w `docs/roadmap-phases.html`
- Re-evaluation trigger: n/d

## REV-025 — brak testu białego `decided`

- Finding: `implementation-review.md` runda 9 / L2
- Severity: low
- Impact: correctness
- Decision: Fix now
- Owner: cursor
- Rationale: walidator odrzuca same spacje, więc test ma to przypiąć.
- Status: verified
- Follow-up: parametr `decided="   "`
- Evidence: `37 passed` w `evidence.md`
- Re-evaluation trigger: n/d
