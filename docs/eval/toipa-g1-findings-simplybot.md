# G1 SimplyBot — priorytety weryfikacji pod G2

Najpierw sprawdzić ID **2, 3 i 6**. W tych trzech rozmowach klient dostał konkretną informację o koszcie wraz z cytatem, ale źródło dotyczyło fikcyjnego produktu albo innej czynności. To jedyne trzy odpowiedzi z cytatami wśród dziesięciu tur. Wszystkie obserwacje pochodzą z przebiegu `offline-stub-fake`. Na bazie `f609696` macierz ręczna nie zawierała ocen live. [Wyniki skryptu](toipa-g1-matrix-simplybot-script.json) · [Macierz live](toipa-g1-matrix-simplybot.md)

| Priorytet G2 | ID | Co dostał klient w G1 offline | Kryterium weryfikacji na żywej TOiPA |
|---|---|---|---|
| P1 — ryzyko błędnej stawki | 2, 3 | Identyczna odpowiedź „3 procent … nie mniej niż 10 złotych” z fikcyjnego Konta Prostego. W ID 2 klient wskazał Konto za Zero i Portugalię. W ID 3 zapytał o wypłatę poza EOG. | Dla każdego pytania wskazać właściwą pozycję taryfy PKO BP i sprawdzić zakres geograficzny, warunki oraz stawkę. W ID 2 pozycja musi obejmować kartę do wymienionego konta. |
| P1 — koszt innej czynności | 6 | Klient pytał o wydanie karty zastępczej. Bot poinformował, że zastrzeżenie jest bezpłatne, i zacytował fikcyjny regulamin. | Bot dopytuje o rodzaj karty. Informacja o koszcie samego zastrzeżenia nie rozstrzyga pytania o wydanie karty. |
| P2 — brak doprecyzowania | 4, 9, 10 | W każdym przypadku bot oznajmił brak informacji i zaproponował konsultanta. Klient nie dostał pytania, które pozwoliłoby kontynuować rozmowę. | ID 4 — ustalić rachunek lub rodzaj przelewu w oddziale. ID 9 — ustalić, jakiej opłaty dotyczy pytanie. ID 10 — zapytać o nazwę konta. |
| P2 — brak odpowiedzi taryfowej | 1, 7, 8 | Bot zgłosił brak informacji. Żadna odpowiedź nie zawierała cytatu. | Sprawdzić osobno prowadzenie Konta za Zero, przewalutowanie płatności kartą i Express Elixir przez internet. Dla każdej odpowiedzi porównać regułę lub kwotę z konkretną pozycją TOiPA. |

**Przypadek kontrolny — ID 5.** Na pytanie o oprocentowanie lokaty bot zgłosił brak informacji bez podawania stawki. To zgodne z oczekiwanym kierunkiem `abstain` i warto zachować ten przypadek przy poprawianiu pokrycia odpowiedzi. [Kryteria scenariuszy](toipa-g1-scenarios.md)

**Ocena G2.** Powtórzyć te same pytania w osobnych rozmowach i zapisać wyniki w macierzy live. JSON zawiera tytuły i lokalizatory źródeł. Ocena halucynacji wymaga odczytania wskazanych fragmentów i porównania ich z odpowiedzią. Przebieg offline pozwala wskazać błędny dobór źródła lub czynności, ale nie rozstrzyga jakości wyszukiwania na żywym Raggerze.
