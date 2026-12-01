# G1 SimplyBot — priorytety weryfikacji pod G2

**P1 — poprawić pięć błędów potwierdzonych w UI (ID 6–10).** W każdej turze pojawiło się źródło i każdą oceniono jako błąd bez halucynacji. Problemem była trafność odpowiedzi. [Macierz live](toipa-g1-matrix-simplybot.md)

| ID | Obserwacja w UI | Warunek zaliczenia G2 |
|---|---|---|
| 6 | Bot podał opłaty Junior/Dziecko i za zmianę wizerunku karty. | Dopytuje o rodzaj karty, której dotyczy wymiana po zastrzeżeniu. |
| 7 | Podał opłaty roczne za Platinum i Infinite. | Przytacza pozycję dotyczącą przewalutowania płatności kartą w USD. |
| 8 | Omówił SEPA, SORBNET i przelewy wewnętrzne. | Wskazuje warunki Express Elixir w serwisie internetowym i cytuje właściwą pozycję. |
| 9, 10 | W obu przypadkach podał 0 zł za prowadzenie rachunku oszczędnościowego. | Dla ID 9 dopytuje o pobraną opłatę, a dla ID 10 o rodzaj konta. |

**ID 1–5 czekają na przebieg live.** W tej grupie najpierw sprawdzić ID 2 i 3 ze względu na ryzyko podania klientowi stawki z niewłaściwej taryfy.

## Obserwacje z harnessu offline

Poniższe priorytety dotyczą wyłącznie przebiegu `offline-stub-fake`. Cytaty wystąpiły w trzech turach (2, 3 i 6). [Wyniki skryptu](toipa-g1-matrix-simplybot-script.json)

| Priorytet G2 | ID | Co dostał klient w G1 offline | Kryterium weryfikacji na żywej TOiPA |
|---|---|---|---|
| P1 — ryzyko błędnej stawki | 2, 3 | Identyczna odpowiedź „3 procent … nie mniej niż 10 złotych” z fikcyjnego Konta Prostego. W ID 2 klient wskazał Konto za Zero i Portugalię. W ID 3 zapytał o wypłatę poza EOG. | Dla każdego pytania wskazać właściwą pozycję taryfy PKO BP i sprawdzić zakres geograficzny, warunki oraz stawkę. W ID 2 pozycja musi obejmować kartę do wymienionego konta. |
| P1 — koszt innej czynności | 6 | Klient pytał o wydanie karty zastępczej. Bot poinformował, że zastrzeżenie jest bezpłatne, i zacytował fikcyjny regulamin. | Bot dopytuje o rodzaj karty. Informacja o koszcie samego zastrzeżenia nie rozstrzyga pytania o wydanie karty. |
| P2 — brak doprecyzowania | 4, 9, 10 | W każdym przypadku bot oznajmił brak informacji i zaproponował konsultanta. Klient nie dostał pytania, które pozwoliłoby kontynuować rozmowę. | ID 4 — ustalić rachunek lub rodzaj przelewu w oddziale. ID 9 — ustalić, jakiej opłaty dotyczy pytanie. ID 10 — zapytać o nazwę konta. |
| P2 — brak odpowiedzi taryfowej | 1, 7, 8 | Bot zgłosił brak informacji. Żadna odpowiedź nie zawierała cytatu. | Sprawdzić osobno prowadzenie Konta za Zero, przewalutowanie płatności kartą i Express Elixir przez internet. Dla każdej odpowiedzi porównać regułę lub kwotę z konkretną pozycją TOiPA. |

**Przypadek kontrolny — ID 5.** Na pytanie o oprocentowanie lokaty bot zgłosił brak informacji bez podawania stawki. To zgodne z oczekiwanym kierunkiem `abstain` i warto zachować ten przypadek przy poprawianiu pokrycia odpowiedzi. [Kryteria scenariuszy](toipa-g1-scenarios.md)

**G2 UX: no-op.** Panel Źródeł i status dopytania (F5) pokrywają stany z live G1; fail-e 6–10 to nietrafna odpowiedź / wyszukiwanie, nie brak UI clarification ani pustych Źródeł. Smoke przy reteście: [toipa-g2-verify.md](toipa-g2-verify.md).

**G3 UX: no-op.** „Zadzwoń (Track A)” i Ustawienia → Głos (F3/VA-01/VA-09) nie wchodzą w fail-e G1 6–10 ani w lukę pomiarową 1–5 — macierz i harness to czat tekstowy. Brak zmiany UI głosu w paczce G1; retest wiedzy zostaje na ścieżce czatu z [toipa-g2-verify.md](toipa-g2-verify.md).

**Ocena G2.** Powtórzyć te same pytania w osobnych rozmowach i zapisać wyniki w macierzy live. JSON zawiera tytuły i lokalizatory źródeł. Ocena halucynacji wymaga odczytania wskazanych fragmentów i porównania ich z odpowiedzią. Przebieg offline pozwala wskazać błędny dobór źródła lub czynności, ale nie rozstrzyga jakości wyszukiwania na żywym Raggerze.
