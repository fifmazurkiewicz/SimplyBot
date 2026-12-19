# Plan

1. **Diagnoza live/offline** — zapisać query, raw response (abstain,
   query_class, tytuły), trafienia po filtrach i porównać z Ragger UI.
2. **Testy czerwone** — czat i głos dla przelewu zagranicznego + produktu,
   krótkie „nie”, oraz kontrakt BLIK bez wywołania HTTP przy błędnej walidacji.
3. **Najmniejsza poprawka** — filtrowanie produktu zależne od dowodu czynności,
   oznaczenie stawki ogólnej, korekta „nie” i diagnostyka walidacji HTTP.
4. **Weryfikacja** — testy skupione, red/green, pełne pytest, ruff, mypy;
   własny bot-core na wolnym porcie i live smoke do 0,10 USD.
5. **Review i dostarczenie** — implementation-review, push, PR, obserwacja CI;
   właściciel wykonuje merge.

## Scenariusze ryzyka zmiany

| ID | Zachowanie | Wpływ | Prawd. | Głębokość | Źródło |
|---|---|---|---|---|---|
| KM-1 | Klient nie dostaje istniejącej stawki, bo produkt usuwa ogólny TOiP | średni | wysokie (incydent) | integracyjny test czatu i głosu, błąd + krawędzie | zgłoszenie P1, R-05 |
| KM-2 | Bot przedstawia stawkę ogólną jako właściwą dla produktu | średni | wysokie (ta sama ścieżka) | test treści i cytatu | zgłoszenie P1, R-05 |
| KM-3 | Krótkie „nie” kończy aktywną rozmowę | średni | wysokie (incydent) | test wieloturowy czatu i głosu | zgłoszenie P1, R-13 |
| KM-4 | Poprawne BLIK zostaje lokalnie odrzucone jako awaria wiedzy | średni | średnie | kontrakt adaptera z obserwowalnym brakiem/wywołaniem HTTP | macierz TOiPA |
| KM-5 | Nadużycie: query/grupy/top_k omijają limity adaptera | średni | niskie | istniejące + skupione testy granic walidacji | R-07, R-09 |

Oceny są konserwatywne i nie obniżają głębokości z mapy ryzyka; właściciel może
je skorygować po wykonaniu testów.
