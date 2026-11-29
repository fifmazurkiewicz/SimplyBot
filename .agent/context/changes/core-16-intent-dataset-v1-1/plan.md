# CORE-16 — plan
Spec: polecenie właściciela i D-90/D-91. Wykonanie w bieżącej sesji, review świeżym agentem.
- [x] Testy CLI najpierw czerwone: osiem odmów w gold; listy bez priorytetu, rozkład, błędne listy/sloty.
- [x] Minimalna zmiana validate.py i test-v1.yaml: listy unikalnych P0, sloty unia, 10 nowych przykładów.
- [x] README i docs/intents.md: wersja, accuracy, D-90/D-91 i zamknięte pytania.
- [x] Walidator, pytest, ruff check/format, mypy, build; review i poprawki.
- [ ] Roadmap Done, regeneracja tablicy, commit i push wyłącznie własnego brancha, sprawdzenie CI.

## Ryzyka i zachowania
Oceny robocze nie obniżają głębokości; docs/testing-strategy.md R-01/R-02/R-06/R-12.
| Scenariusz | Wpływ | Prawd. | Źródło | Test |
|---|---|---|---|---|
| Osiem odmów znika z accuracy | średni | średnie | D-91, R-01 | integralność korpusu, odrzucenie starego tagu |
| Bot wybiera arbitralny priorytet lub gubi potrzebę | średni | średnie | D-90, R-12 | poprawna lista i odwrócona kolejność, dokładne etykiety w korpusie |
| Uszkodzona lista daje fałszywy wynik | średni | średnie | R-01 | pusta/jednoelementowa/powtórzona/nieznana/zagnieżdżona lista |
| Nadużycie przemyca sekret przez slot multi | wysoki | niskie | D-05, R-02/R-06 | CLI odrzuca sekret; istniejący test unsafe YAML |
Testy dotyczą kontraktu danych, bezpieczeństwo zachowania bota dopiero CORE-02/CORE-10. Bez zmiany architektury.
