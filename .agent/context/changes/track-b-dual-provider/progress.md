# progress — track-b-dual-provider

## Cel

Dokumentacja i plan Track B z dwoma dostawcami (Gemini Live + ElevenLabs
Agents), bez implementacji kodu produktu. Branch: `docs/track-b-dual-provider`.

## Status

| Krok | Stan | Notatka |
|---|---|---|
| Worktree + branch od `origin/main` | Done | `.worktrees/cursor` |
| Research Gemini Live + ElevenLabs (docs) | Done | 2026-12-06; linki w ADR 0002 §7 |
| `docs/vision.md` **D-97** + częściowe D-23/D-25 | Done | D-94–D-96 = głos (Q-48–50, #207) |
| ADR 0002 | Done | `docs/adr/0002-track-b-dual-provider.md` |
| `docs/open-questions.md` Q-51…Q-55 | Done | Q-48–50 Rozstrzygnięte na bazie #207 |
| `docs/roadmap.md` S5 + TB/GL + nota EB | Done | |
| Kanban `roadmap-kanban.html` | Done | `render_roadmap_kanban.py` + TRACKS GL/TB |
| Archify `track-b.*` | Done | finalize pass; etykiety D-97 |
| Renumber + rebase | Done | D-94→D-97; baza `docs/owner-decisions-voice-q48-50` |
| Push + PR (bez merge) | Done | PR #206; po merge #207 rebase na `origin/main` |

## Decyzje w tej zmianie

- **D-97** (nie D-94) — dual-provider Track B, wymóg właściciela 2026-12-06.
- Q-51…Q-55 otwarte.

## Artefakty

- ADR: `docs/adr/0002-track-b-dual-provider.md`
- Diagram: `docs/architecture/track-b.html` (+ `.architecture.json`, receipts)
- Pytania: Q-51…Q-55
