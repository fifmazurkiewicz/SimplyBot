# Plan

## Ryzyka zmiany

| Scenariusz | Wpływ | Prawdopodobieństwo | Test | Źródło |
|---|---|---|---|---|
| Przewalutowanie bez produktu niepotrzebnie kosztuje i może zgadnąć | wysoki | średnie | tura z atrapą: clarify, 0 search | live #7, D-106 |
| Cytowana wiedza o lokacie jest błędnie liczona jako porażka | średni | wysokie | walidacja źródła scenariusza + harness | live #5, D-114 |
| Bot odpowie na #8/M2/M4 bez dowodu, maskując błąd retrieval | wysoki | średnie | zachować testy „dowód albo dopytanie/abstain” | live run, R-05 |
| Zmiana naruszy zakres Claude’a | średni | średnie | diff bez M6/BLIK/foreign-transfer | polecenie koordynatora |

## Etapy

1. Zmienić kanoniczne oczekiwanie #5 i opis zakresu wiedzy.
2. Dodać wczesne dopytanie dla `currency_conversion`; zaktualizować testy atrap.
3. Zapisać raport 10/15 oraz podział bot/Ragger/provider w dokumentacji eval.
4. Testy celowane, pełne bramki, implementation review, PR do main.
