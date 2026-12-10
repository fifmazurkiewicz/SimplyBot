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
