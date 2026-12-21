# Plan review

## Zakres i kontrakty

Plan pokrywa trwałość tekstu/głosu, zredagowanych tur, Debug, kanału, czasu,
metadanych i surowego nagrania. Zachowuje kontrakty API, limity i istniejące usuwanie
admina. Eskalacje/flow są jawnie poza zakresem, ponieważ wymaganie dotyczy rozmów.

## Ryzyka i testy

R-17, R-18, R-25 i R-26 mają przypisane testy integracyjne. Restart będzie badany na
nowej instancji store oraz aplikacji, nie przez mock wywołań SQLite.

## Założenia

Nowa zmienna 30 dni zastępuje dla rozmów dotychczasowe 90 dni z D-108; osobna retencja
nagrania pozostaje. To bezpośrednio wynika z wymagania użytkownika i zostanie zapisane
jako D-122.

## Wynik

**Approve.** Plan nadaje się do implementacji natywnej; kryteria i komendy weryfikacji
są jawne.
