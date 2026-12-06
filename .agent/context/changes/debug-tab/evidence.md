# Evidence — debug-tab

## Tests

- `pytest services/bot-core/tests/test_debug_trace.py` — 6 passed (zapis, 403, maskowanie, ragger)
- `pytest …/test_admin_conversations.py …/test_bot_core_turns.py …/test_bot_core_drex.py` — green
- `vitest src/DebugView.test.tsx` — 2 passed (render/zwijanie, nav admin)

## Manual / gaps

- Brak pełnego UI e2e w przeglądarce w tej sesji
- Drex comparison często `pending` w tej samej turze (async shadow) — status widoczny w śladzie
- `pending_clarification` dopiero po merge #211; snapshot przez getattr już gotowy
