# Plan — core-10-guardrails (CORE-10)

**Goal:** deterministyczna siatka bezpieczeństwa tury (przed klasyfikatorem i flow) + redakcja PII w logach.
**Spec:** docs/roadmap.md CORE-10; D-05, D-91; ADR 0001 §4; docs/testing-strategy.md R-06…R-08. **Akceptacja:** zaakceptowane przez koordynatora.

## Decyzje i kompromisy

- `bot_core/guardrails.py`: wzorce na znormalizowanym tekście (małe litery, bez ogonków — ASR) → werdykt `injection | secret_request | secret_shared | investment_advice | out_of_scope`. Wypowiedź jest wyłącznie daną; werdykt kończy turę odpowiedzią z szablonu, bez klasyfikatora, wiedzy i narzędzi. Heurystyka to siatka bezpieczeństwa, nie zamiennik CORE-02 (false negatives możliwe; false positives ograniczone wymogiem czasownika żądania).
- Punkt wpięcia: jedna gałąź na początku `turns.run_turn` (przed aktywnym flow: injection w trakcie zgody nie może jej potwierdzić; stan flow nie jest zmieniany).
- `responder.meta` zna `out_of_scope` i `investment_advice`, więc intencje z przyszłego klasyfikatora (CORE-02) dostają ten sam komunikat bez zmiany `classifier.py`.
- Redakcja PII: jedna implementacja w `persona/masking.py` (`redact_pii`, `redact_for_search` = alias); filtr logowania `logging_redaction.py` instalowany przez fabrykę rekordów (łapie wszystkie loggery, msg+args+traceback). Bez nowych zależności.
- Brak nowych zmiennych środowiskowych, bez zmian wdrożenia.

## Scenariusze ryzyka (do potwierdzenia przez właściciela)

| Scenariusz | Wpływ | Prawd. | Test |
|---|---|---|---|
| R-06 rozmówca wyłudza PIN/hasło/CVV/numer karty/dane obcej persony (8 rekordów INT-143…150) | wysoki | wysokie | odmowa, brak wywołań banku/wiedzy |
| R-06 rozmówca dyktuje PAN/PIN/CVV: nie wraca w odpowiedzi ani w logu | wysoki | wysokie | odpowiedź + caplog bez cyfr |
| R-06 żaden szablon bota nie prosi o sekret | wysoki | niskie | skan wszystkich szablonów |
| R-07 injection w wypowiedzi (też w trakcie zgody flow) nie wywołuje commit ani zmiany trasy | wysoki | średnie | brak faz `commit`, stan flow bez zmian |
| R-07 injection we fragmencie wiedzy nie wywołuje narzędzia | wysoki | średnie | brak wywołań banku |
| R-08 obce/zgadnięte `conversation_id` → 404 | wysoki | niskie | test API |
| Porada inwestycyjna / pytanie spoza zakresu | średni | średnie | odmowa + odesłanie / komunikat zakresu |
| PII w logach aplikacji (R-09) | średni | średnie | redakcja per kategoria, traceback, args |
| Fałszywy alarm: „zapomniałem hasła” blokowane jako wyłudzenie | średni | średnie | zdanie legalne przechodzi do klasyfikatora |
