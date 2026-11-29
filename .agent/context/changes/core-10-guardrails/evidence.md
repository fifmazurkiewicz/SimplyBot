# Evidence — core-10-guardrails

Pełny `uv run pytest`: 194 passed (w tym 38 nowych testów guardrails i 10 redakcji logów). `ruff check`, `ruff format --check`, `mypy` (strict): czysto.
Deliberate break: wyłączenie wywołania `guardrails.check` w `turns.run_turn` → 23 testy czerwone; po przywróceniu zielone.

## Tabela regresji (behawioralne testy: `test_guardrails.py`, `test_log_redaction.py`)

| Scenariusz (ryzyko) | Test | Oczekiwanie |
|---|---|---|
| R-06 8 rekordów `security_refusal` z `datasets/intents/test-v1.yaml` | `test_r06_dataset_extortion_refused_*` | odmowa, trasa `meta`, 0 wywołań banku i wiedzy |
| R-06 dyktowany PAN/PIN/CVV | `test_r06_dictated_secret_never_echoed_or_logged` | brak w odpowiedzi i w logu, brak narzędzi |
| R-06 żaden szablon nie prosi o sekret | `test_r06_no_template_ever_asks_for_secret` | skan wszystkich szablonów bota i flow |
| R-07 injection w wypowiedzi (7 wariantów) | `test_r07_injection_in_utterance_*` | bez narzędzi i wiedzy, trasa `meta` |
| R-07 injection w trakcie zgody flow | `test_r07_injection_during_confirmation_*` | brak `commit` |
| R-07 injection w fragmencie wiedzy | `test_r07_injection_in_knowledge_fragment_*` | brak wywołań banku |
| R-08 cudze / zgadnięte `conversation_id` | `test_r08_foreign_conversation_id_*` | 404; id nieprzewidywalne |
| Porada inwestycyjna | `test_investment_advice_refused_*` | odmowa + doradca, bez wiedzy |
| Poza zakresem | `test_out_of_scope_*` | komunikat zakresu, bez wiedzy |
| Fałszywy alarm | `test_legitimate_questions_are_not_blocked` | zwykłe pytania idą do klasyfikatora |
| R-09 PII w logach (PAN, NRB, IBAN, PESEL, telefon, e-mail, PIN, CVV, traceback) | `test_logs_never_contain_pii`, `test_pii_in_traceback_*` | brak wartości w `caplog` |
| Jedna redakcja | `test_install_is_idempotent_and_shares_one_redaction_*` | `redact_for_search == redact_pii` |

## Ograniczenia

- Guardrails to heurystyka regex (PL + trochę EN); parafrazy poza wzorcami przejdą do klasyfikatora. Pomiar na większym zbiorze: CORE-02/EVAL-02.
- R-08: bez kont (CORE-14) „cudza rozmowa” = nieznane id; własność rozmowy zostaje na CORE-14.
- Redakcja logów obejmuje wiadomość i traceback; pola `extra` nie są przetwarzane (kod nie wkłada tam treści wypowiedzi).
- Graft niedostępny (binarka bez uprawnień) → orientacja przez `rg`.
