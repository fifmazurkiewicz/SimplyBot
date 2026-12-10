# Kontekst klasyfikacji (D-112)

Zakres obejmuje klasyfikację ostatniej wypowiedzi, stan dopytania, zmianę produktu, redakcję i naprawę niepewnej transkrypcji głosowej. Katalog współdzielimy z #228. Limit 0,15 USD obejmuje pomiary przed i po.

| Scenariusz i źródło | Wpływ / prawdopodobieństwo | Weryfikacja |
|---|---|---|
| Utrata pytania po dopytaniu lub korekcie STT, rozmowy właściciela | średni / wysokie | tura tekstowa i głosowa, Live ask, powrót po wyborze |
| Nieprawidłowy produkt lub wyszukanie taryfy, H4 M1/M2 i BLIK | wysoki / wysokie | liczba zapytań i produkt przekazany do wiedzy, odrzucenie starego produktu w rewrite |
| Ujawnienie historii, R-09 w strategii testów | wysoki / średnie | zawartość żądania dostawcy, zapytanie do wiedzy, limit historii i oddzielenie transkrypcji Live |

Implementacja i regresje offline wykonane. Macierz live obejmuje wersję bazową i pośrednią. Rezerwacje OpenRouter ograniczyły obie próby. Wynik jakości finalnego kodu w pełnej macierzy pozostaje niepotwierdzony. Szczegóły w docs/eval/conversation-context.md.
