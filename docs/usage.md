# Użycie SimplyBot

Stan S0: rozmowa tekstowa z bot-core. Wiedza pochodzi z dwóch fikcyjnych
dokumentów (`services/bot-core/src/bot_core/fixtures/knowledge.json`, D-85).

## Czat w przeglądarce

Uruchom bot-core i UI ([instalacja](installation.md)), otwórz http://127.0.0.1:5173.
Bot wita się, odpowiada strumieniowo, pokazuje źródła pod odpowiedzią i frazę
„Chwileczkę, sprawdzam.”, gdy szuka dłużej. Po pożegnaniu pole się blokuje —
„Nowa rozmowa” zaczyna od nowa. Gdy bot-core nie działa albo rozmowa wygasła
(restart bot-core), UI pokazuje komunikat i podpowiada, co zrobić.

## Czat w terminalu

```bash
uv run --package bot-core bot-core-chat
```

Przykładowa rozmowa:

```
Bot: Dzień dobry, tu SimplyBot. W czym mogę pomóc?
> Ile kosztuje wypłata z bankomatu za granicą?
Bot: Wypłata z bankomatu za granicą kosztuje 3 procent wypłacanej kwoty, nie mniej niż 10 złotych.
Bot: Źródło: Taryfa opłat i prowizji — Konto Proste (fikcyjna).
> Jaki jest kurs bitcoina?
Bot: Nie mam tej informacji w dokumentach banku.
Bot: Mogę przekazać sprawę konsultantowi.
> Dziękuję, do widzenia
Bot: Dziękuję za rozmowę. Do widzenia.
```

## Przez API

```bash
uv run --package bot-core uvicorn bot_core.main:app --host 127.0.0.1 --port 8000
```

Tura zwraca strumień SSE (`sentence`, `filler`, `final`); przykład `curl` i
pełny kontrakt: [api-reference.md](api-reference.md). Rozmowy są w pamięci
procesu — restart lub `--reload` je czyści.

## Co jeszcze nie działa

Klasyfikator LLM i akcje w mock-banku (S1), konta, podgląd rozmów i polityki
bezpieczeństwa (S2), głos (S3), prawdziwy Ragger (S4). Plan: [roadmap.md](roadmap.md).
