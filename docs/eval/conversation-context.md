# Macierz TOiPA — kontekst rozmowy

Trzy przebiegi każdego z 16 scenariuszy na odrębnych instancjach, porty 19381 i 19382. Wersja bazowa to 8f4fa13. Drugi pomiar obejmuje pierwszą implementację historii i wyboru produktu, przed integracją katalogu #228 i poprawkami z review. Licznik zalicza scenariusz, gdy wszystkie jego tury spełniają oczekiwania.

| Scenariusz | Przed | Wersja pośrednia |
|---|---:|---:|
| 1 | 1/3 | 1/3 |
| 2 | 1/3 | 1/3 |
| 3 | 0/3 | 1/3 |
| 4 | 1/3 | 1/3 |
| 5 | 0/3 | 0/3 |
| 6 | 1/3 | 1/3 |
| 7 | 0/3 | 0/3 |
| 8 | 0/3 | 0/3 |
| 9 | 1/3 | 1/3 |
| 10 | 1/3 | 1/3 |
| M1 | 0/3 | 0/3 |
| M2 | 0/3 | 0/3 |
| M3 | 0/3 | 0/3 |
| M4 | 0/3 | 0/3 |
| M5 | 0/3 | 0/3 |
| M6 | 0/3 | 0/3 |

Łącznie 6/48 i 7/48. Zbędne wywołania Raggera 2 → 1, brakujące 25 → 24. W obu instancjach wystąpił błąd rezerwacji „spend limit exceeded”. Drugi i trzeci przebieg każdej instancji miały po 0/16. Takie tury nie pozwalają ocenić jakości klasyfikacji. Wcześniejsze 8/14 i 7/14 pochodziły z innej macierzy.

Szacunek harnessu wynosi 0,0572 USD i 0,0576 USD (łącznie 0,1148 USD). Każda instancja miała limit OpenRouter 0,075 USD. Dokładne rozliczenie dostawcy jest niedostępne w API tury. Ostateczny kod sprawdzono offline z syntetycznym dostawcą.

## Pomiar po #231 (D-115)

Trzy przebiegi każdego z 16 scenariuszy na trzech instancjach, limit 0,80 USD na instancję. Licznik zalicza scenariusz, gdy wszystkie jego tury spełniają oczekiwania.

| Metryka | Wartość |
|---|---:|
| Scenariusze zaliczone (łącznie) | 32/48 |
| Przed (wersja bazowa / pośrednia) | 6/48 / 7/48 |
| Timeouty tur | 0 |
| Brakujące wywołania Raggera | 0 |

**Pełna tabela per scenariusz nie została zachowana.** Wyniki scenariuszy 1–10 oraz M4 i M5 przepadły i nie są tu podane. Poniżej tylko wiersze odzyskane z wcześniejszego szkicu. Ten dokument nie zawiera nowego przebiegu.

| Scenariusz | Wynik | Opis nieprzejścia |
|---|---:|---|
| M1 | 2/3 | 1× po wskazaniu „Konto za Zero” odpowiedź „Nie mam tej informacji” (brak trafienia w Raggerze dla scalonego pytania). |
| M2 | 2/3 | 1× `provider_error` odpowiadacza (zewnętrzny błąd dostawcy). |
| M3 | 2/3 | 1× `OpenRouterError` klasyfikatora w pierwszej turze (kaskada: kolejne tury bez kontekstu), 1× „Nie mam tej informacji” po wskazaniu produktu. |
| M6 (BLIK) | 0/3 | Tura „a ile kosztuje sam blik?” (3/3) oraz 1× „przelew blik w koncie za zero” kończą się „Baza wiedzy jest niedostępna”, przy `ragger_ms` 2–3 ms: wyszukiwanie odrzucane niemal natychmiast, bez realnego zapytania sieciowego. Przyczyna niepotwierdzona; bada ją gałąź `fix/knowledge-miss-product-scope`. |

### Błędy dostawcy

Cztery tury z 75 zakończyły się błędem dostawcy LLM: 2× `OpenRouterError` u klasyfikatora i 2× `provider_error` u odpowiadacza. Przyczyna niepotwierdzona. W logach nie ma śladu „spend limit”, ale logi nie zawierają treści błędu, więc nie da się go wykluczyć.

## Kalibracja kosztu harnessu

API tury nie zwraca kosztu, więc harness szacuje go ze stałych cen jednostkowych. Poprzednie wartości (0,0004 USD za klasyfikację, 0,0012 USD za odpowiedź) zaniżały koszt. Nowe: 0,0035 USD za klasyfikację i 0,0090 USD za odpowiedź z wiedzy, skalibrowane do realnych ok. 0,007–0,010 USD na turę z wiedzą (pomiar właściciela z 2026-12-11). Harness raportuje teraz także liczbę timeoutów oraz liczbę zaliczonych scenariuszy. Koszt całego pomiaru po #231 nie został zachowany.

