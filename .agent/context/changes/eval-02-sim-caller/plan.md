# EVAL-02 — plan

Specyfikacja i plan: **zaakceptowane przez koordynatora** (upoważnienie właściciela).

## Decyzje

- Nowy pakiet workspace `eval/simulator` (`eval_simulator`); bot-core bez zmian,
  wejście publiczne: `bot_core.main.create_app(classifier=…)`.
- Klient LLM: `OpenRouterClient` z CORE-02, bez drugiego HTTP. Klient ma stałą nazwę
  funkcji `classify_intents`; rozmówca podaje własny schemat i prompt (kompromis
  zamiast zmiany bot-core, które zakazano zmieniać). Skutek: model i limity cen z CORE-02.
- Budżet: jeden `CostBudget` (interfejs `reserve/settle` klienta) wspólny dla klasyfikatora
  bota i rozmówcy; brak `usage.cost` zatrzymuje przebieg (zachowanie klienta).
- Wynik: eskalacja = trasa `escalation` w evencie `final`; cel = deklaracja rozmówcy
  (niezweryfikowana bez mock-banku); reszta = porażka z powodem.

## Scenariusze ryzyka (do potwierdzenia przez właściciela)

| Scenariusz | Wpływ | Prawdop. | Test |
|---|---|---|---|
| Przebieg po cichu przekracza budżet i zużywa płatne API | wysoki (koszt) | średnie | budżet odmawia, wyczerpany stop, brak kosztu → stop |
| Rozmówca dostaje oczekiwane zachowanie bota i raport jest pozorny | średni | średnie | prompt nie zawiera przebiegu/narzędzi |
| Zawieszona rozmowa (pętla) | średni | średnie | limit tur, give_up, koniec przez bota |
| Błąd dostawcy rozbija cały raport | niski | wysokie | wynik `failed` z powodem |
| Klucz lub nagłówek w raporcie (nadużycie sekretu) | wysoki | niskie | test raportu; testy z zablokowaną siecią |
