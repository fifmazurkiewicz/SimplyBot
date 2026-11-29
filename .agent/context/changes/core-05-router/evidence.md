# Evidence — core-05-router

## Commands

| Command | Result |
|---|---|
| `uv run --package bot-core pytest services/bot-core/tests -q` (pierwszy pass) | 105 passed |
| Follow-up REV-01…08: `../../.venv/bin/python -m pytest -q` | **119 passed** |
| Verification close U-1…U-3: `../../.venv/bin/python -m pytest -q` | **123 passed** |
| `ruff check src tests` | All checks passed |
| `ruff format --check src tests` | 38 files already formatted |
| `mypy src` | Success: no issues found in 27 source files |
| Deliberate break: `_safe_search_query` bez `redact_for_search` | RED (`test_knowledge_search_query_is_pii_redacted`); restore → GREEN |
| Deliberate break: abandon → `_commit_block` | RED (5 abandon tests); restore → GREEN |

## Regression table (`test_router_turns.py` + VR-02)

| Test | Behavior | Regression caught |
|---|---|---|
| `test_knowledge_route_answers_with_citation_from_fake_client` | knowledge → cytat | utrata FakeKnowledge / cytatu |
| `test_action_route_runs_full_block_card_flow_via_turns` | action → start_flow + commit | IND-REV-02: brak start_flow |
| `test_escalation_route_ends_safely_without_knowledge_search` | escalation bez Raggera | search przy eskalacji |
| `test_active_flow_wins_over_new_knowledge_intent` | aktywny flow > nowa intencja | classify+search w trakcie flow |
| `test_active_flow_abandon_topic_change_closes_without_commit` | zmiana tematu → close bez commit, potem knowledge | REV-01/07 + U-1: cancel+commit |
| `test_active_flow_anuluj_in_selecting_card_closes_without_commit` | anuluj w wyborze karty bez commit | REV-03 + U-1 |
| `test_active_flow_abandon_phrases_close_without_commit` (×4) | frazy U-3 → close bez commit | U-3: utknięcie w pętli zgody / fałszywy commit |
| `test_knowledge_without_search_query_clarifies_without_search` | brak query → dopytanie | REV-02/04: `search("")` / surowy tekst |
| `test_knowledge_search_query_is_pii_redacted` | PII zredagowane w query | REV-02/06: wyciek PESEL/email |
| `test_run_turn_continue_flow_exception_…` | wyjątek → clear store + 2. tura | REV-05 / VR-02 |

## Remaining risks

- StubClassifier nadal wstawia surowy tekst jako `search_query` (S0) — granica
  `redact_for_search` chroni Raggera; właściwe `search_query` z LLM → CORE-02.
- U-2 Skip: imiona/adresy nie redagowane w `/search` (re-eval D-79 / CORE-10).
- Heurystyka `wants_abandon` nadal listą fraz — pełniejszy classifier → CORE-02.
- Dashboard eskalacji (CORE-09) poza zakresem.
