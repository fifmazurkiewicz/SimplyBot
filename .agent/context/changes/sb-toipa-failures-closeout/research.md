# Research

## Zweryfikowane fakty

- Karta wymaga analizy 16 niezaliczonych scenariuszy, poprawek promptów/routera i pomiaru.
- Pomiar po #231: 32/48, 0 timeoutów, 0 brakujących wywołań Raggera.
- Pełne wyniki 1–10, M4 i M5 przepadły; nie ma dowodu, które z nich nie przeszły.
- Zachowane: M1 2/3 (retrieval po wyborze produktu), M2 2/3 (provider error),
  M3 2/3 (classifier provider error + retrieval), M6 0/3 (wyłączony z tej karty).
- 4/75 tur miały błędy zewnętrznego dostawcy LLM; brak danych pozwalających
  przypisać root cause bot-core.
- Harness ma 16 scenariuszy; jeden run pozostałych 15 ma szacowany koszt poniżej
  0,30 USD według jego skalibrowanych stawek.
- Graft nadal niedostępny (`Permission denied`); użyto dokumentów i celowanego `rg`.

## Ograniczenia

- Nie czytać `.env`; procesy mogą dostać go wyłącznie przez `uv run --env-file .env`.
- Nie restartować współdzielonych portów 8080/8001/8002/5173.
- Nie zmieniać scenariuszy przelewu zagranicznego i M6/BLIK.

## Następny dowód

Uruchomić istniejące testy offline chroniące D-106/D-110/D-115 i wygenerować mapę
scenariusz → test. Jeśli pozostaje luka danych, wykonać jeden run live na własnym
porcie bot-core, bez M6, i wykorzystać Debug zapisany przez harness.

## Wynik jednego runu live (2026-12-19)

- Zakres: 1–10, M1–M5; M6 wyłączony; 22 tury.
- Wynik: 10/15, koszt szacowany 0,161 USD, 0 timeoutów, 100% trafności
  intencji dla tur z oczekiwaniem.
- #5: odpowiedź z cytatem z dokumentu oprocentowania (stare oczekiwanie `abstain`).
- #7: poprawne dopytanie po zbędnym wywołaniu Raggera.
- #8: poprawna intencja i search, ale brak dowodu identycznej stawki → clarify.
- M2: poprawny `konto_aurum` i search, ale 0 cytatów → abstain.
- M4: poprawny `pko_konto_za_zero`, `answered_pending=true` i search, ale 0 cytatów → abstain.
