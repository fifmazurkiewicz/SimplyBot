# Evidence
- Merge: 205 passed, 30 subtests. CORE-08 red: ModuleNotFoundError bot_core.answer.
- CORE-08 green: 216 passed, 30 subtests, mypy: 68 source files OK. ruff po formatowaniu do ponowienia.
- REV-01/02 red: 2 failed (PII w payloadzie; access_blocked odrzucone dla nadmiarowego channel / query 700).
- Etap 3 green (cursor): 221 passed, 30 subtests; ruff check/format clean; mypy 68 OK; uv build bot-core+mock-bank.
- CORE-02 Claude REV-01…04 verified na tym samym branchu; REV-05 partial; REV-06/07 Skip (accepted).
- Wywołania płatne: 0, koszt 0 USD.

| Test | Zachowanie / regresja | Zmiana łamiąca |
|---|---|---|
| fees_answer_cites_only_retrieved_source_and_masks_input | odpowiedź opłat z krótkim cytatem i zredagowanym PII | usunięcie redakcji lub lokalnego cytatu |
| no_evidence_never_calls_model | brak dowodów, także sprzeczny status, bez LLM | usunięcie kontroli status/hits |
| invalid_or_unsupported_answer_fails_closed | błędne indeksy, typy, obce pola → nie wiem | usunięcie walidacji |
| bank_results_only_use_prompt_safe_view_and_no_full_iban_output | raw dane bankowe nie wchodzą do LLM, pełny IBAN nie wychodzi | serializacja data_for_code |
| unavailable_knowledge_does_not_call_model | awaria wiedzy bez LLM | usunięcie status guard |
| llm_knowledge_question_reaches_default_fixture_and_returns_citation | klasyfikator → wiedza → generator → SSE/cytat | pominięcie answerer w TurnDeps |
| known_irrelevant_slot_is_dropped_without_losing_access_blocked | zachowanie dostępności przy nadmiarowym znanym slocie | odrzucanie całej klasyfikacji |
| openrouter_redacts_pii_on_wire_preserving_last_four_hint | PESEL/karta/IBAN/mail/telefon poza siecią, hint 0042 pozostaje | brak redakcji granicy HTTP |
