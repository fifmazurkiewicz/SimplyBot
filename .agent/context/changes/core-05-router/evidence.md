# Evidence — core-05-router

## Commands

| Command | Result |
|---|---|
| `uv run --package bot-core pytest services/bot-core/tests -q` | 105 passed |
| `ruff check` (router/turns/responder/tests) | All checks passed |
| `ruff format --check` | OK after format |
| Deliberate break: action → needs_knowledge | RED (`0012` missing); restore → GREEN |

## Regression table (`test_router_turns.py`)

| Test | Behavior | Regression caught |
|---|---|---|
| `test_knowledge_route_answers_with_citation_from_fake_client` | knowledge → cytat | utrata FakeKnowledge / cytatu |
| `test_action_route_runs_full_block_card_flow_via_turns` | action → start_flow + commit | IND-REV-02: brak start_flow |
| `test_escalation_route_ends_safely_without_knowledge_search` | escalation bez Raggera | search przy eskalacji |
| `test_active_flow_wins_over_new_knowledge_intent` | aktywny flow > nowa intencja | classify+search w trakcie flow |

## Remaining risks

- StubClassifier nie zwraca `action`/`escalation` do czasu CORE-02 — ścieżka produkcyjna gotowa, e2e z LLM później.
- Dashboard eskalacji (CORE-09) poza zakresem.
