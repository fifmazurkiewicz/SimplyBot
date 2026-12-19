# SB-toipa-failures-closeout

## Cel

Zdiagnozować i domknąć niezaliczone scenariusze macierzy TOiPA 32/48, rozdzielając
przyczyny między bot-core, Ragger i zewnętrznego dostawcę LLM.

## Zakres

- Scenariusze 1–10 i M1–M5, z wyłączeniem pracy nad przelewem zagranicznym.
- M6 (BLIK w Koncie za Zero) wyłączony — bada `simplybot-claude`.
- Najpierw testy offline i Debug; najwyżej jeden mały live run ≤0,30 USD.
- Gałąź od `origin/main`, PR do `main`, bez merge.

## Niewiadoma wejściowa

Pełna tabela 16 porażek po #231 nie została zachowana. `conversation-context.md`
ma tylko M1–M3 i M6, więc pozostałych przyczyn nie wolno rekonstruować z pamięci.
