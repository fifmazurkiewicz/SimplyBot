# Implementation review: roadmap-phases-board

Baza pierwszej rundy: `origin/main` (`c6dd551`). Baza rundy danych scalonych: `5bb9cef`.
Zakres: worktree `.worktrees/cursor-board`, gałąź `feat/roadmap-phases-board`.
Graft MCP niedostępny; użyto CLI Graft i odczytu plików.

## Runda 1

**Approve** po poprawkach H1/H2/M1–M3. Recenzent: świeży subagent.

## Runda 2 — dane scalone

Recenzent: świeży subagent `ed3b05a2-33af-4742-ac7a-e4febd165bfd`. Nie edytował plików. Nie uruchamiał pytest/ruff/Chrome; te dowody są w `evidence.md`.

**Werdykt recenzenta: approve.** Brak ustaleń critical/high/medium.

### Low

- L1 brak testu złego `proposed_by` → dopisany `test_post_phases_rejects_invalid_proposed_by`
- L2 brak testu boardu Raggera z zależnością `SB-…` → dopisany `test_post_phases_accepts_ragger_board_with_simplybot_dep`
- L3 `file://` brało stary `localStorage` przed osadzonym JSON-em → najpierw porównanie stempla, potem flaga lokalnego zapisu, żeby import nie ginął po przeładowaniu
- L4 port do Raggera wymaga podmiany `#embedded-phases` razem z JSON-em → uwaga informacyjna na późniejszy port, nie defekt tej zmiany SimplyBot

### Pokrycie

Scalony JSON, `proposed_by` w szczegółach, szare chipy zależności o obcym prefiksie, brak ostrzeżeń fazy dla brakujących `RG-…`, tytuł z `data.app`, walidacja POST bez wymaganego `author`.

### Dowody

`pytest` 16 passed, ruff OK, Chrome `file://` i HTTP+CDP: tytuł `SimplyBot · Stan i fazy`, chipy Raggera, szczegóły z `Zaproponowali`.

## Runda 3 — poprawka file://

Recenzent: ten sam niezależny subagent, ponowny odczyt bez edycji.

**Werdykt: approve.** Porównanie stempla zastąpiono flagą lokalnego zapisu. Świeże `file://` i stary wpis bez flagi biorą osadzony scalony JSON; import z flagą zostaje po przeładowaniu.

Pozostałe low: flaga nie jest czyszczona automatycznie przy kolejnej wysyłce danych w trybie `file://`. HTTP czyta plik JSON i tego nie dotyczy.

## Werdykt końcowy

**Approve** dla danych scalonych po poprawkach L1–L3 i rundzie 3. L4 zostaje jako warunek późniejszego portu do repo Raggera.
