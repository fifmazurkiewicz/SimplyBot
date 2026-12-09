# Plan — debug-tab

## Scope

Backend ślad tury + endpoint admin + zakładka Debug + link z JSON Raggera + docs (D-105, roadmap CORE-16, api-reference) + testy.

## Out of scope

Track B; zmiana logiki dialogu/timeoutu wiedzy; Langfuse outbound.

## Tasks

1. `debug_trace.py`: collector, mask_secrets, dialog snapshot, outcome reason
2. Persist na StoredTurn; zbieranie w `run_turn` / knowledge / bank wrapper / ShadowClassifier
3. Endpoint admin + pytest (zapis, 403, maskowanie)
4. UI DebugView + nav + api + Vitest
5. vision D-105, roadmap CORE-16, api-reference; PR

## Acceptance

Admin widzi prompty (z wersją), klasyfikator in/out, Ragger req/resp, akcje bank, outcome; user 403; sekrety zamaskowane; CI zielone.
