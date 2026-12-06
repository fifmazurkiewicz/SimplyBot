# H0 — sync Archify + dokumentacja po F1–F5 / G1–G3

## Goal

Diagramy `docs/architecture/*` i dokumentacja (roadmap, architecture, vision/ACL/API,
eval, kontrakty bot↔Ragger) zgodne z `origin/main` po F1–F5 i G1–G3; walidacja Archify pass.

## Status

- [x] Branch `docs/h0-sync` od `origin/main` (worktree `.worktrees/cursor`)
- [x] Leftover F3: `f3-voice-settings-ui/progress.md` (PR #186 merged) włączony do tego PR
- [x] Plan faz H (H0–H4) w `docs/roadmap.md` + render `roadmap-kanban.html`
- [x] Sync diagramów overview / track-a / track-b + Archify finalize (validate/deliver/check/browser-check pass)
- [x] Sync docs (architecture, usage, index, API, ADR §3, intents, demo-ragger, eval README, installation, vision D-85, Track B notatka)
- [x] PR #204 + CI zielone (`de0f58e`) → **ready to merge — H0** (bez merge na main)

## Notes

Granice: tylko docs/diagramy. Golden/bench nietknięte. Track B / EB: stan właściciela
w panelu ElevenLabs — opis bez wymyślania Done.

Archify: zainstalowany skill 3.0.1 (dostępne 3.3.4 — bez auto-update).
Track-a: po `resolvedCrossovers` przywrócono layout sprzed drugiej rundy pozycji
(zgodnie z limitem Archify); bramki automatyczne pass.

## Rozbieżności znalezione

- Docs nadal opisywały FakeKnowledge jako domyślny MVP (architecture/usage/index/ADR/intents/installation).
- Brak sekcji `voice-settings` w api-reference mimo F3/#186–187 na main.
- Overview/track-a: etykiety „MVP: fake” / Fake jako główna ścieżka knowledge.
- Track B: EB przedstawiane jak aktywny build w kodzie — doprecyzowano „poza kodem / panel”.
