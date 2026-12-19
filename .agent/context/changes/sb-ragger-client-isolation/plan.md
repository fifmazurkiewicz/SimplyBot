# Plan

## Ryzyka zmiany

| Scenariusz | Wpływ | Prawdopodobieństwo | Test | Źródło |
|---|---|---|---|---|
| Klient traci wyniki/cytaty lub trace ID | średni | średnie | MockTransport: search i mapowanie | karta, D-79, R-05 |
| Upload/lista/job zmieniają odpowiedzi admin API | średni | średnie | integracja FastAPI + atrapa Raggera | karta, istniejące testy F1 |
| Błąd dostawcy wycieka lub uruchamia retry | średni | średnie | atrapa błędów, liczba żądań, brak treści w logu | karta, AGENTS.md |
| Złośliwy tekst klienta wysyła PII do Raggera | wysoki | niski | istniejący test redakcji na przewodzie | D-110, threat model |

Oceny są konserwatywne; globalna mapa R-01…R-13 czeka na potwierdzenie właściciela.

## Etapy

1. Dodać centralny moduł i typowane kody błędów.
2. Przełączyć wiring na jeden obiekt klienta, zachowując dependency injection.
3. Zaktualizować importy/testy i usunąć HTTP z dawnych modułów.
4. Uruchomić testy celowane, ruff, format-check, mypy i pełny pytest.
5. Wykonać implementation-review; zatrzymać się przed push/PR po zgodę właściciela.
