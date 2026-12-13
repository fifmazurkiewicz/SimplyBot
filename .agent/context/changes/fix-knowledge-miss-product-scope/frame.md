# P1 — knowledge miss przy zakresie produktu

## Problem

SimplyBot po pytaniu „Ile kosztuje przelew zagraniczny?” i deklaracji „Konto za
zero” odpowiada brakiem informacji, mimo że Ragger znajduje właściwy ogólny
dokument TOiP. Po odpowiedzi krótkie „Nie.” bywa błędnie uznane za pożegnanie.

## Wynik oczekiwany

- Produkt sesji preferuje dokument produktu tylko wtedy, gdy zawiera on dowód
  pytanej czynności; w przeciwnym razie ogólny TOiP pozostaje dostępny.
- Odpowiedź z ogólnego TOiP ma cytat i jasno nazywa stawkę ogólną.
- Krótkie „nie” po odpowiedzi nie kończy rozmowy; bot pyta, czy może pomóc w
  czymś jeszcze.
- Lokalnie odrzucone żądanie Raggera jest rozróżnialne od awarii sieci/usługi.

## Granice

Bez zmian API publicznego, wdrożenia i architektury. Bez odczytu `.env`, bez
użycia portów 8080/8002/5173/8000. Live smoke maksymalnie 0,10 USD.
