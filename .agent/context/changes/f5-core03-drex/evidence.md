# Dowody CORE-03

- RED: nowy moduł testów nie mógł zaimportować bot_core.drex (brak implementacji).
- GREEN: 17 przypadków test_bot_core_drex.py PASS po poprawce REV-001.
- Celowe uszkodzenie: zastąpiono wynik LLM przez greeting/meta; test_llm_returns_before_drex_and_late_log_contains_both_decisions zrobił się czerwony. Przywrócono kod; ponownie GREEN.
- Niezależny reviewer odtworzył REV-001 na rzeczywistym LLMClassifier i mock transportach: budżet równy rezerwacji LLM, Drex startujący pierwszy blokował LLM. Poprawiono priorytet, dodano regresję z jedną pozostałą rezerwacją.
- Pierwsza pełna weryfikacja: 453 passed, 1 istniejący skip RAG-04, 30 subtests; Ruff lint/format, mypy (122 pliki), build trzech pakietów PASS. Końcowa weryfikacja po zmianie kolejności poniżej w progress/review.
- Żadnych płatnych wywołań ani realnych kluczy; sieć jest blokowana przez conftest. Live API pozostaje nieweryfikowane, kontrakt z oficjalnej dokumentacji.

| Test | Zachowanie | Regresja / zmiana powodująca błąd |
|---|---|---|
| choice_contract_redacts_input_and_uses_budget | Endpoint/model/choice, redakcja PAN, rezerwa przed POST | surowe dane lub zły format API |
| llm_returns_before_drex_and_late_log_contains_both_decisions | LLM wraca mimo zablokowanego Drex, obie pewności/decyzje w późnym logu | join/czekanie na Drex albo zmiana wyniku LLM |
| drex_failure_never_changes_llm_or_leaks_provider_body (4) | timeout, 500, obca etykieta, brak kosztu → LLM bez zmian | propagacja awarii, logowanie body lub tekstu |
| exhausted_budget_prevents_drex_request | brak środków → brak HTTP | POST przed rezerwą |
| shadow_saturation_skips_extra_work_without_blocking_llm | nadmiar zadania → busy i wynik LLM | nieograniczona kolejka lub oczekiwanie |
| factory_wires_shadow_for_openrouter_and_keeps_stub_offline | rzeczywista fabryka łączy dostawców; stub bez shadow | zapomniane podłączenie integracji |
| llm_error_is_preserved_without_spending_on_shadow | awaria LLM bez kosztu shadow | uruchamianie Drex mimo nieudanego LLM |
| last_available_budget_goes_to_llm_not_shadow | ostatnia rezerwa dla LLM | uruchomienie/rezerwa Drex przed LLM |
| malformed_confidence_is_rejected (5) | bool/string/null/out-of-range odrzucone | zaufanie niewalidowanej pewności |
| missing_usage_keeps_reservation_and_prevents_more_spend | nieznany koszt nie zwalnia rezerwy | darmowe ponowienie po nieznanym rachunku |

Końcowa weryfikacja po REV-001: 454 passed, 1 istniejący skip RAG-04,
30 subtests; lint/format, mypy i build 3 pakietów PASS. Niezależny ponowny reviewer:
APPROVE, 17 focused tests + Ruff PASS.

Po rebase na 8c859a2: 459 passed, 1 skip, 30 subtests; niezależny reviewer
potwierdził APPROVE i 35 testów Drex + tracing PASS. W bazie ujawniono Ruff
SIM103 w _valid_host Langfuse; zastąpiono równoważny if/False/True bezpośrednim
return not (warunek), bez zmiany kontraktu/API. Powtórzono lint i testy tracingu.
