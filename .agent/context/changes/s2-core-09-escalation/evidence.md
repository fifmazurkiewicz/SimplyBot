# Evidence — s2-core-09-escalation

## Regression table

| Test | Behavior | Regression caught | Break that fails it |
|---|---|---|---|
| `test_fraud_escalates_immediately_without_bank_actions` | Fraud → escalation, zero bank tools, ticket | Akcja bankowa zamiast eskalacji | Pusty `FRAUD_INTENTS` |
| `test_two_misunderstandings_then_escalate` | 2 dopytania, 3. unclear → misunderstanding | Brak limitu / pętla | Nie inkrementować licznika |
| `test_escalation_interrupts_active_flow_without_commit` | Flow + fraud → brak commit | Commit po interrupt | Peek bez hard interrupt |
| `test_caller_anger_escalates_and_stores_ticket` | caller_anger → ticket | Brak zapisu złości | Usunąć ANGER_INTENTS |
| `test_escalation_transcript_redacts_pii` | PESEL/email zredagowane | Surowy PII w GET | Pominąć redact_utterance |

## Verification

| Gate | Result |
|---|---|
| `pytest services/bot-core/tests` | 128 passed |
| Deliberate break fraud | RED (`action` vs `escalation`) → restore GREEN |
| ruff check / format | pass |
| mypy `services/bot-core/src` | Success, 32 files |
| Graft | niedostępny (Permission denied) |

## Notes

- A-26 protective_lock pozostaje MB-02; CORE-09 eskaluje fraud natychmiast (decyzja D1).
- UI admina = CORE-12.
