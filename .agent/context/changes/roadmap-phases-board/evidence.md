# Evidence: roadmap-phases-board

## Komendy

- `uv run pytest datasets/tests/test_roadmap_phases_server.py datasets/tests/test_render_roadmap_kanban.py -q` → 11 passed
- `uv run ruff check` + `ruff format --check` na zmienionych plikach Pythona → OK
- Headless Chrome `--dump-dom` na `http://127.0.0.1:8766/roadmap-phases.html` oraz `file://…/docs/roadmap-phases.html`

## TDD

- Czerwony: brak `PHASES_JSON` (AttributeError), potem 5 błędów fixture.
- Zielony: zapis poprawnego JSON, odrzucenie P9 / oversized / ujemnego i brakującego Content-Length / braku `app`.
- Celowe zepsucie: dopuszczenie `P9` → test schematu czerwony (`200 == 400`), potem przywrócone.

## Przeglądarka

- HTTP: `#save-state` = `zapisano`, karty wyrenderowane, kanban pod `/roadmap-kanban.html` zawiera link „Stan i fazy”.
- `file://`: `#save-state` = `tryb pliku / localStorage`, treść biznesowa i karty obecne (kopia JSON w HTML).
- Nie klikano DnD ani modala w prawdziwej sesji użytkownika; dump DOM po JS.

## Tabela regresji testów serwera

| Test | Zachowanie | Regresja |
|---|---|---|
| `test_post_phases_writes_valid_json` | poprawny board zapisany atomowo | zapis pomija `order` albo zostawia `.tmp` |
| `test_post_phases_rejects_invalid_schema_without_write` | P9 → 400, plik bez zmian | walidacja priorytetu wyłączona |
| `test_post_phases_rejects_oversized_body` | za duże body → 400 | brak limitu |
| `test_post_phases_rejects_negative_content_length` | `Content-Length: -1` → 400 | limit omijany |
| `test_post_phases_rejects_missing_content_length` | brak nagłówka → 400 | odczyt bez limitu |
| `test_post_phases_rejects_missing_app_without_write` | brak `app` → 400 | schemat briefu nieegzekwowany |
| `test_get_phases_html_and_json` | GET strony i JSON | nowe trasy 404 |
| `test_comment_route_still_rejects_unknown_task` | `/comment` nadal 400 | zepsuta stara trasa |
| `test_unknown_get_is_not_found` | nieznany GET → 404 | handler łyka obce ścieżki |
| `test_post_phases_accepts_external_dep_and_merged_fields` | zapis bez `author`, z `generated`, `proposed_by` i zależnością `RG-…` | scalony JSON nie da się zapisać |
| `test_post_phases_rejects_unknown_own_prefix_dep` | brakująca zależność `SB-…` → 400 | literówka we własnym id przechodzi jako zależność zewnętrzna |
| `test_shipped_phases_json_validates` | `docs/roadmap-phases.json` przechodzi walidację | board nie wstaje na danych scalonych |
| `test_post_phases_rejects_invalid_proposed_by` | `proposed_by` jako tekst → 400, plik bez zmian | zły kształt `proposed_by` nadpisuje JSON |
| `test_post_phases_accepts_ragger_board_with_simplybot_dep` | board `RG-…` może zależeć od brakującej karty `SB-…` | port do Raggera odrzuca zależność zewnętrzną |

## Dane scalone (2026-12-19)

- Źródło: `.git/phases-planning/simplybot-merged.json` (różnica względem pliku w docs: końcowy znak nowej linii).
- `uv run pytest datasets/tests/test_roadmap_phases_server.py datasets/tests/test_render_roadmap_kanban.py -q` → 16 passed
- ruff check/format na `scripts/roadmap_server.py` i teście serwera → OK
- Chrome `file://`: tytuł `SimplyBot · Stan i fazy`, `#save-state` = `tryb pliku / localStorage`, chipy `Ragger · RG-…`, brak ostrzeżeń fazy dla `RG-…`
- Chrome `file://` + CDP: świeże otwarcie = 28 kart scalonych; stary `localStorage` bez flagi lokalnej (`author: claude`, karta `SB-old`) nadal pokazuje 28 kart scalonych; po zapisie lokalnym (`roadmap-phases-json-local=1`) import z kartą `SB-imported` zostaje po przeładowaniu
- HTTP + CDP: 28 kart, `#save-state` = `zapisano`; szczegóły `SB-ragger-client-isolation` pokazują chipy Raggera, zależność `SB-ragger-contract-pin` oraz `Zaproponowali: ragger-codex, simplybot-claude`
- Nie uruchamiano ponownie współdzielonych aplikacji; serwer weryfikacyjny na 8766 był tymczasowy i został zatrzymany.

## Won't do i refs (2026-12-19)

Oczekiwane zachowanie ze zlecenia właściciela: kolumna `wontdo`, wyszarzone karty, przenoszenie jak w innych kolumnach, opcjonalne ukrycie, brak ostrzeżeń dla kart w `wontdo`, ostrzeżenie gdy aktywna karta zależy od karty w `wontdo`, `refs` jako małe chipy w szczegółach.

| Test | Zachowanie | Regresja |
|---|---|---|
| `test_post_phases_accepts_wontdo_and_refs` | zapis `phase=wontdo` i `refs` | board nie zapisze odrzuconej karty |
| `test_post_phases_rejects_unknown_phase_without_write` | `phase=done` → 400 | nieznana kolumna nadpisze JSON |
| `test_post_phases_rejects_invalid_refs_without_write` | `refs: [1]` → 400 | zły kształt `refs` nadpisze JSON |

- TDD czerwony: `wontdo` → 400, `refs` jako tekst → 200
- Celowe zepsucie: usunięcie `wontdo` z `PHASE_IDS` → test akceptacji czerwony; przywrócone
- `uv run pytest datasets/tests/test_roadmap_phases_server.py datasets/tests/test_render_roadmap_kanban.py -q` → 19 passed
- ruff OK
- Chrome HTTP+CDP: kolumny backlog/F1/F2/F3/wontdo; przeniesienie `SB-ops-maintenance-cycle` do Won't do daje klasę `wontdo` bez ostrzeżenia; ukrycie kolumny zostawia 4 kolumny; przy ukrytej kolumnie strzałka w prawo z F3 zostawia kartę w F3; `SB-ragger-client-isolation` ostrzega `Zależność w Won't do: SB-ragger-contract-pin`; szczegóły pokazują chipy `ADR-0001` i `docs/threat-model.md`
- Lokalna zmiana `order` w `docs/roadmap-phases.json` sprzed tej rundy została przywrócona do HEAD, żeby commit obejmował tylko Won't do i `refs`

## Uproszczenie kart (2026-12-19)

Oczekiwane zachowanie ze zlecenia właściciela: twarz karty = tytuł, jedno zdanie `business`, linia agent/priorytet/rozmiar i `🔗` z liczbą; id, technical, refs i lista zależności tylko w szczegółach; przyciski ruchu małe i widoczne przy hover/focus, nadal z klawiatury; nagłówek kolumny = nazwa + licznik + jedno zdanie celu biznesowego, technical pod „więcej”; karty Won't do zwinięte do tytułu.

- `uv run pytest datasets/tests/test_roadmap_phases_server.py datasets/tests/test_render_roadmap_kanban.py -q` → 19 passed
- ruff check/format na serwerze i teście faz → OK
- Chrome `file://` + CDP: 28 kart; twarz `SB-ragger-contract-pin` bez id i technical, tytuł 15 px, szare zdanie 12 px, meta `claude P0 M`; `SB-ragger-client-isolation` pokazuje `🔗 3` bez chipów zależności; szczegóły mają id, Technikę, listę zależności, `codex · P0 · M`; „więcej” otwiera cel techniczny F1; przyciski `display:none` do hover/focus, potem `flex`; `ArrowRight` przenosi `SB-uvicorn-factory` F1→F2, przycisk w lewo wraca; karta Won't do pokazuje sam tytuł, a szczegóły nadal mają agenta/priorytet/rozmiar
- Brak automatycznego testu struktury HTML; pokrycie tej rundy to smoke CDP

## Korekta twarzy karty (2026-12-19)

Oczekiwane zachowanie ze zlecenia właściciela: na twarzy każdej karty dwie linie „Technicznie:” i „Biznesowo:” (etykiety pogrubione, tekst mniejszy); id, refs i lista zależności nadal w szczegółach; POST `/phases` odrzuca kartę bez niepustego `technical` albo `business`; formularz wymaga obu pól.

| Test | Zachowanie | Regresja |
|---|---|---|
| `test_post_phases_rejects_blank_card_text_without_write` | pusty albo sam biały `technical`/`business` → 400, plik bez zmian | pusta karta nadpisze JSON |

- TDD czerwony: cztery przypadki `200 == 400`
- Zielony: `uv run pytest datasets/tests/test_roadmap_phases_server.py datasets/tests/test_render_roadmap_kanban.py -q` → 23 passed
- Celowe zepsucie: wyłączenie `strip()` → te same cztery testy czerwone; przywrócone
- ruff check/format OK
- Chrome `file://` + CDP: 28/28 kart ma obie linie; `SB-ragger-client-isolation` bez id i bez listy zależności na twarzy, szczegóły nadal mają id, Technikę i zależności; karta Won't do też ma obie linie; formularz nie zapisuje samych białych znaków w polu biznes albo technika, a po uzupełnieniu dodaje kartę
- Po poprawkach przeglądu: edycja z `business` równym samym spacjom zostawia dialog i komunikat `Podaj opis biznesowy.`; import z białym `technical` rzuca błąd i nie zmienia danych; po Anuluj i ponownym otwarciu zapis poprawionej karty przechodzi

## Kolumna Accepted (2026-12-19)

Oczekiwane zachowanie ze zlecenia właściciela: kolumna Accepted między F3 a Won't do; przy wejściu do Accepted albo Won't do zapamiętać `from_phase` i pokazać chip „z F2”; przy cofnięciu zaproponować powrót; Accepted ma zielone obramowanie i pełne Technicznie/Biznesowo; licznik w nagłówku; opcjonalny filtr tylko zaakceptowanych; POST przyjmuje `accepted` i opcjonalne `from_phase` z backlog/F1/F2/F3.

| Test | Zachowanie | Regresja |
|---|---|---|
| `test_post_phases_accepts_accepted_and_from_phase` | zapis `accepted` + `from_phase=F2` | board nie zapisze zaakceptowanej karty |
| `test_post_phases_rejects_invalid_from_phase_without_write` | złe `from_phase` → 400, plik bez zmian | Accepted/Won't do/done nadpisze JSON |
| `test_post_phases_accepts_wontdo_from_phase_and_omitted_from_phase` | `wontdo` + `from_phase=F3` oraz brak pola | Won't do nie zapamięta fazy albo stare karty przestaną się zapisywać |

- TDD czerwony: `accepted` → 400
- Celowe zepsucie: wyłączenie walidacji `from_phase` → 5 przypadków `200 == 400`; przywrócone
- `uv run pytest datasets/tests/test_roadmap_phases_server.py datasets/tests/test_render_roadmap_kanban.py -q` → 30 passed
- ruff OK
- Chrome `file://` + CDP: kolumny backlog/F1/F2/F3/accepted/wontdo; przeniesienie `SB-ontology-product-id` do Accepted daje `from_phase=F2`, chip `z F2`, zielone obramowanie, pełny opis techniczny i nagłówek `Accepted 1`; potwierdzenie powrotu wraca do F2; filtr zostawia tylko Accepted; Won't do z F3 pokazuje `z F3` i wraca do F3; ukrycie Won't do zostawia 5 kolumn

## P0 drag&drop (2026-12-19)

Oczekiwane zachowanie: kartę da się przeciągnąć między kolumnami, także na pustą kolumnę i nagłówek; zmiana zapisuje się w `docs/roadmap-phases.json`.

Czerwony dowód przed poprawką, Chrome HTTP CDP na `http://127.0.0.1:8766/roadmap-phases.html`:
- drop na kartę F2 działał
- drop na nagłówek F2/Accepted: `dragenter` bez `preventDefault`, potem `dragend` bez `drop`, karta zostawała w F1
- drop poniżej krótkiej pustej kolumny trafiał w `#board` (`align-items:start`), `dragover` bez `preventDefault`
- po ruchu do Accepted stary proces serwera z 19:57 zwracał `błąd zapisu: nieznana kolumna karty …`

| Test | Zachowanie | Regresja |
|---|---|---|
| CDP native drag `SB-ragger-contract-pin` | Backlog → F1 → Accepted → Won't do → F1, każde `zapisano` i zgodny JSON | drop na kolumnę nie zmienia fazy albo POST odrzuca `accepted` |

- Zielony: kolumny po `align-items:stretch` mają tę samą wysokość; `dragenter`/`dragover` wołają `preventDefault`; ścieżka zapisała `from_phase=F1` w Accepted i Won't do; konsola bez wyjątków
- Drop na `h2` pustej kolumny Accepted: UI `accepted`, `#save-state` = `zapisano`, JSON `phase=accepted`, `from_phase=F1`
- Po przeglądzie: zapasowe dopasowanie kolumny przy dropie na `#board` sprawdza też `clientY`
- `uv run pytest datasets/tests/test_roadmap_phases_server.py datasets/tests/test_render_roadmap_kanban.py -q` → 30 passed
- ruff OK
- Brak automatycznego testu HTML DnD w CI; dowód to CDP. JSON po próbie przywrócony do danych sprzed ruchu.

## Decyzja właściciela na karcie (2026-12-19)

Oczekiwane zachowanie: karta z `decision=accepted` pokazuje mały zielony znaczek „✓ zaakceptowane”; POST dopuszcza `decision` ∈ accepted/rejected i niepuste `decided`.

| Test | Zachowanie | Regresja |
|---|---|---|
| `test_post_phases_accepts_decision_and_decided` | zapis `accepted`/`rejected` z datą | board nie zapisze decyzji właściciela |
| `test_post_phases_rejects_invalid_decision_fields_without_write` | zła decyzja albo puste `decided` → 400, plik bez zmian | `maybe` albo białe `decided` nadpisze JSON |

- TDD czerwony: 5 przypadków `200 == 400`
- Celowe zepsucie: wyłączenie walidacji `decision` → 3 przypadki czerwone; przywrócone
- `uv run pytest datasets/tests/test_roadmap_phases_server.py datasets/tests/test_render_roadmap_kanban.py -q` → 37 passed
- ruff OK
- Chrome HTTP CDP: 18 znaczków `✓ zaakceptowane`; 7/7 kart F1 oznaczonych; 10/10 Won't do bez znaczka
- `#embedded-phases` zgodne z `docs/roadmap-phases.json`
