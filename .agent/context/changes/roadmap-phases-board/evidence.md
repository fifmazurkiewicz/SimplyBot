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
