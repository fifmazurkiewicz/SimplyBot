# Evidence — s2-core-09-escalation

## Regression table

| Test | Behavior | Regression caught | Break that fails it |
|---|---|---|---|
| `test_fraud_escalates_immediately_without_bank_actions` | Fraud → escalation, zero bank tools, ticket | Akcja bankowa zamiast eskalacji | Pusty `FRAUD_INTENTS` |
| `test_two_misunderstandings_then_escalate` | 2 dopytania, 3. unclear → misunderstanding | Brak limitu / pętla | Nie inkrementować licznika |
| `test_escalation_interrupts_active_flow_without_commit` | Flow + fraud → brak commit; store pusty | Commit / brak clear | Peek bez hard interrupt |
| `test_caller_anger_escalates_and_stores_ticket` | caller_anger → ticket | Brak zapisu złości | Usunąć ANGER_INTENTS |
| `test_escalation_transcript_redacts_pii` | PESEL/email/tel zredagowane | Surowy PII w GET | Pominąć redact_utterance |
| `test_parallel_knowledge_and_fraud_keeps_ended` | Race knowledge+fraud → ended True, 1 ticket | `ended=False` / 2 ticketty | `ended = reply.end` bez OR |
| `test_harsh_phrase_with_action_intent_does_not_escalate` | Ostra fraza + akcja ≠ anger | False positive escalate | Hardcode anger na „bzdura” |
| `test_misunderstanding_counter_resets_after_clear_intent` | unclear×2 → clear → unclear nie eskaluje | Brak resetu | Nie zerować licznika |
| `test_flow_peek_classifier_failure_continues_flow` | Awaria peek → flow dalej | Fail-closed na błąd | Re-raise w peek |
| `test_redact_covers_pan_nrb_iban_pin` | PAN/NRB/IBAN/PIN/PESEL spaced | Wyciek / zła etykieta | Usunąć regex |

## Verification (2026-11-29, independent fixes)

| Gate | Result |
|---|---|
| `pytest …/test_escalation.py` | 21 passed |
| `pytest escalation + bot_core_turns + router_turns` | 53 passed |
| ruff check / format | pass |
| mypy `services/bot-core/src` | Success, 32 files |
| Graft | niedostępny |

## Notes

- A-26 protective_lock = MB-02; CORE-09 eskaluje fraud natychmiast (D1).
- `caller_anger` w katalogu; emisja LLM = CORE-02 / codex (`progress.md`).
- UI admina = CORE-12; auth escalations = CORE-14.

## Regresje integracji

| Test | Zachowanie / źródło | Regresja / zmiana powodująca błąd |
|---|---|---|
| test_anger_catalog_supports_local_routes_and_confidence (4 cases) | docs/intents caller_anger, granice akcji/human_agent i confidence | usunięcie caller_anger ze schematu/trasy; brak progu; zmiana poprawnych lokalnych tras |

RED: 4 failures przed rozszerzeniem katalogu. GREEN: 39 testów klasyfikatora; pełny suite 287 +30 subtests. Dotychczasowe testy eskalacji oraz odpowiedzi/timeoutów przechodzą bez osłabiania oczekiwań.

| test_clear_multiple_intents_after_two_misunderstandings_offer_choice | D-90/R-12; po 2 unclear dwa jasne tematy → wybór, bez ticketu i końca | usunięcie guard len(intents)<=1 powoduje błędną eskalację |

Końcowe 288 passed +30 subtests, lint/format/mypy pass. Build obu pakietów pass.
