# Progress — ux-spec (branch docs/ux-spec)

Zmiana dokumentacyjna: specyfikacja UX frontendu. Bez kodu UI i bez zmian kontraktu (ADR 0001 nietknięty).

| Krok | Status | Data | Notatka |
|---|---|---|---|
| Plan | Done | 2026-11-29 | zakres wg zadania: `docs/ux/frontend-spec.md` (8 sekcji), UI-xx w roadmapie, Q-48…Q-55; mały ryzyko, bez osobnego plan.md |
| Orientacja | Done | 2026-11-29 | Graft niedostępny (`graft check`: permission denied; MCP CONNECTION_CLOSED) → `rg` i odczyt plików |
| Analizy roli (4× Sonnet, równolegle) | Done | 2026-11-29 | frontend lead, UX researcher, UI designer, security/identity; surowe raporty w scratchpadzie sesji, nie w repo |
| Synteza → `docs/ux/frontend-spec.md` | Done | 2026-11-29 | rozbieżności rozstrzygnięte: diagnostyka w tym samym SSE bramkowana capability (nie osobny trace); `user` L1, `admin` L1–L3 (Q-48) |
| Roadmapa: UI-00…UI-14, ścieżka `UI`, W-7 | Done | 2026-11-29 | istniejące priorytety bez zmian; żadne UI-xx nie jest P0 (S1 działa na obecnym czacie) |
| Open questions Q-48…Q-55 | Done | 2026-11-29 | status Otwarte, z rekomendacją |
| Tablica | Done | 2026-11-29 | `scripts/render_roadmap_kanban.py` (+ ścieżka UI w TRACKS i kolorach); ruff check/format na skrypcie |
| Testy | N/A | 2026-11-29 | brak kodu produkcyjnego; weryfikacja: renderer tablicy parsuje UI-xx i Q-48…Q-55 |
| Review (drugie przejście, niezależne: nie) | Done | 2026-11-29 | poprawione: nazwa persony wg seed.yaml, `lang="pl"` już jest; spójność odnośników Q-xx i UI-xx sprawdzona |
| Push, PR, CI | patrz PR | 2026-11-29 | bez merge |

## Otwarte
- Diagram Archify (przepływ ekranów, data flow diagnostyczny): nie powstał; warunek startu UI-02/UI-07 (W-7).
- Oceny AB-1…AB-15 to propozycje, nie zmieniają `docs/testing-strategy.md` do decyzji właściciela.
- Zmiana ADR 0001 §2 tylko zaproponowana (Q-49).
