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

## Runda 4 — Won't do i refs

Recenzent: świeży subagent `9b7b5883-2fe6-4cb1-929d-919a38c5c1af`, potem ponowny odczyt po poprawkach.

Pierwsza ocena: revise. M1 — przy ukrytej kolumnie ruch z F3 zapisywał `wontdo`. M2 — lokalna zmiana `order` w JSON nie należała do tej zmiany. Poprawione: `visibleCols()`, JSON przywrócony do HEAD, etykieta przełącznika, test `refs: [1]`, etykieta Refs.

**Werdykt po poprawkach: approve.** Pozostałe low: wyszarzenie kart obniża kontrast; właściciel wymagał wyszarzonych kart.

## Runda 5 — uproszczenie kart

Recenzent: świeży subagent `8909f780-8b6c-4add-8a51-d7cdb4a60f55`, potem ponowny odczyt po poprawkach. Nie edytował plików.

Pierwsza ocena: approve z low L1–L4. L1 cele 32 px, L2 agent/priorytet/rozmiar znikały z UI po zwinięciu Won't do, L3 licznik zależności bez `aria-label`, L4 `summary` „więcej” bez pierścienia fokusu strony. Poprawione przed commitem.

**Werdykt po poprawkach: approve.** Info: ostrzeżenie zależności zostaje na aktywnej karcie, bo poprzednie P1 wymaga widocznego ostrzeżenia.

## Runda 6 — korekta twarzy karty

Recenzent: świeży subagent `18f873ff-4de9-4c49-b166-42d568c18fb1`, potem dwa ponowne odczyty po poprawkach. Nie edytował plików.

Pierwsza ocena: approve z low L1/L2. L1 zapis samych białych znaków bez komunikatu. L2 import JSON omijał wymóg niepustych opisów. Po poprawce L1 recenzent zgłosił M1: stary `customValidity` blokował kolejny zapis po Anuluj. `openEdit` czyści walidację przed otwarciem.

**Werdykt po poprawkach: approve.**

## Runda 7 — kolumna Accepted

Recenzent: świeży subagent `6d3d2c41-bf54-45e9-84cd-2d19322096f4`, potem ponowny odczyt po poprawkach. Nie edytował plików.

Pierwsza ocena: approve z low L1–L3. L1 etykieta grupy filtrów. L2 `RANK` bez `accepted`. L3 import nie sprawdzał `from_phase`. Poprawione: „Filtr kolumn”, pominięcie zależności w Accepted przy ostrzeżeniu późniejszej fazy, walidacja fazy przy imporcie, test `wontdo` + brak `from_phase`.

**Werdykt po poprawkach: approve.**

## Runda 8 — P0 drag&drop

Recenzent: świeży subagent `6b8d31be-3572-4dcb-88ab-871fc1722a69`. Nie edytował plików. Nie uruchamiał pytest/ruff/Chrome; te dowody są w `evidence.md`.

Pierwsza ocena: approve z low L1/L2. L1 zapasowe dopasowanie kolumny tylko po X. L2 brak osobnego dowodu dropu na nagłówek. Poprawione: `clientY` w prostokącie kolumny; CDP drop na `h2` Accepted.

**Werdykt po poprawkach: approve.**

## Runda 9 — znaczek decyzji właściciela

Recenzent: świeży subagent `915ba558-e933-416c-b409-64440e50312f`. Nie edytował plików. Nie uruchamiał pytest/ruff/Chrome; te dowody są w `evidence.md`.

Pierwsza ocena: approve z low L1/L2. L1 kontrast znaczka w ciemnym motywie. L2 brak testu `decided` ze spacjami. Poprawione: jaśniejszy zielony w dark mode; parametr `"   "`.

**Werdykt po poprawkach: approve.**

## Werdykt końcowy

**Approve.**
