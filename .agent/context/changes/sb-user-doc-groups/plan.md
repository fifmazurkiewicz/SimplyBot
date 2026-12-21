# Plan — SB-user-doc-groups (D-125)

Wymagania właściciela 2026-12-21: użytkownik widzi grupy z dostępem i tworzy własne, admin widzi
wszystkie, wybór grupy w czacie i głosie. Zależność: Ragger PR #274 (`/v1/groups`, scope `groups`).

## Ryzyka (oceny do potwierdzenia przez właściciela; w `docs/testing-strategy.md` R-26…R-29)

| Scenariusz | Wpływ | Prawdop. | Test |
|---|---|---|---|
| Cudza grupa wpisana ręcznie (start, zmiana, domyślna, dokumenty) | wysoki | średnie | `test_doc_groups.py` abuse → 404, brak wyszukiwania |
| Usunięty członek dalej czyta grupę w otwartej rozmowie | wysoki | średnie | tura wraca do `simplybot` |
| Usunięcie grupy bez potwierdzenia / nie-admin / awaria Raggera | wysoki | niskie | 422/403, rejestr zostaje |
| Pętla tworzenia grup | średni | niskie | limit 10 przed wywołaniem Raggera |

## Etapy
1. Rejestr + członkostwo (accounts SQLite), `DocGroupStore`.
2. Klient Raggera: create/delete group, upload/list per grupa.
3. Routery `/v1/groups`, `/v1/me/groups`, `/v1/admin/groups`, `doc_group` w rozmowie/głosie/live.
4. UI: Moje grupy, selektory, Dokumenty grupy per grupa.
5. Dokumentacja, diagram, testy pytest/vitest/e2e.
