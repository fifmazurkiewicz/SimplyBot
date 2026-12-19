# Progress: strona „Stan i fazy” + board faz

Źródło planu: `.git/phases-planning/build-spec.md` (P1).
Gałąź: `feat/roadmap-phases-board` w worktree `.worktrees/cursor-board`.
Worktree `.worktrees/cursor` zostawiony bez zmian (`fix/voice-tts-crackle`, niezacommitowane `planning-out/`).

## Status

- [x] Dane `docs/roadmap-phases.json` (kopia planu Claude + `order`)
- [x] Testy `POST /phases` (najpierw czerwone)
- [x] `scripts/roadmap_server.py`: GET strony/JSON, POST `/phases`
- [x] `docs/roadmap-phases.html`
- [x] Link z renderera kanbanu
- [x] Weryfikacja pytest/ruff + przegląd implementacji
- [x] Commit lokalny (push/PR tylko za zgodą)
- [x] Dane scalone: `simplybot-merged.json` → `docs/roadmap-phases.json`
- [x] `proposed_by` w szczegółach karty; zależności o innym prefiksie jako szary chip
- [x] HTML bez stałej nazwy aplikacji; walidacja dopuszcza `generated` i zależności zewnętrzne
- [x] Ponowny przegląd implementacji po danych scalonych
- [x] Kolumna Won't do (`wontdo`) i opcjonalne `refs`
- [x] Walidacja POST `/phases` i testy dla `wontdo`/`refs`
- [x] Przegląd implementacji kolumny Won't do
- [x] Uproszczenie twarzy kart, nagłówków kolumn i zwinięcie Won't do
- [x] Przegląd implementacji uproszczenia kart
- [x] Korekta właściciela: „Technicznie” i „Biznesowo” na twarzy każdej karty; walidacja niepustych pól
- [x] Test odrzucenia pustego `technical`/`business`
- [x] Przegląd implementacji korekty kart
- [x] Kolumna Accepted, `from_phase` i filtr zaakceptowanych
- [x] Walidacja POST `/phases` i testy dla `accepted`/`from_phase`
- [x] Przegląd implementacji kolumny Accepted
- [x] P0: drag&drop kart między kolumnami
- [x] Dowód przejścia Backlog→F1→Accepted→Won't do i zapisu JSON
- [x] Przegląd implementacji poprawki drag&drop
- [x] Znaczek decyzji właściciela i walidacja `decision`/`decided`

## Ryzyka tej zmiany

Mapa `docs/testing-strategy.md` nie obejmuje lokalnego serwera roadmapy. Scenariusze zmiany (szkic, oceny do potwierdzenia właściciela):

| ID | Scenariusz | Wpływ | Prawd. | Głębokość |
|---|---|---|---|---|
| RP-01 | Zapis boardu nadpisuje albo psuje `docs/roadmap-phases.json` | średni | średnie | test HTTP: poprawny JSON zapisany, zły schemat nie rusza pliku |
| RP-02 | **Nadużycie:** zbyt duże albo nie-JSON żądanie `POST /phases` | średni | średnie | test limitu rozmiaru i odrzucenia bez zapisu |
| RP-03 | Nowe trasy psują istniejące `/comment` i `/decide` | średni | niskie | smoke: nieznana ścieżka 404, `/comment` nadal 400 dla złego id |
| RP-04 | Zapis karty bez opisu technicznego albo biznesowego psuje odczyt boardu | średni | średnie | test POST: puste albo białe `technical`/`business` → 400, plik bez zmian |
| RP-05 | Zapis karty w Accepted albo z błędnym `from_phase` psuje board albo gubi poprzednią fazę | średni | średnie | test POST: `accepted` + `from_phase=F2` zapisane; złe `from_phase` → 400, plik bez zmian |
| RP-06 | Nie da się przeciągnąć karty do innej kolumny, zwłaszcza pustej albo na nagłówek | średni | wysokie | CDP: drop na pustą kolumnę i nagłówek zmienia fazę i zapisuje JSON; obejście strzałkami zostaje |
| RP-07 | Zapis decyzji właściciela gubi `decision`/`decided` albo przyjmuje złą wartość | średni | średnie | test POST: `accepted`+data zapisane; zła decyzja → 400, plik bez zmian |
