# eval-simulator (EVAL-02)

Tekstowy symulowany rozmówca: LLM gra personę ze scenariusza `datasets/scenarios/`
(SC-01…SC-06) i rozmawia z bot-core przez `POST /v1/conversations/{id}/turns`
(in-process ASGI, bez serwera). Klient LLM to `bot_core.openrouter.OpenRouterClient`
(CORE-02); rozmówca przekazuje mu własny schemat wywołania funkcji (`say`, `status`).

- Rozmówca widzi persona + cel + pierwszą wypowiedź; oczekiwanego zachowania bota nie widzi.
- Wynik per scenariusz: `goal_achieved` / `escalated` / `failed` + powód, liczba tur,
  koszt z `usage.cost`, transkrypt. Limit tur: 8.
- `goal_achieved` to deklaracja rozmówcy (`verified=false`): stan mock-banku nie jest
  sprawdzany, dopóki flowy akcji (CORE-05/06) nie są zintegrowane.
- Wspólny limit kosztu (domyślnie 0.30 USD) dla klasyfikatora, odpowiedzi LLM bota i rozmówcy; rezerwa przed każdym POST, bez retry. Błąd transportu lub brak usage zatrzymuje dalsze płatne wywołania.
- Domyślnie offline stub; LLM wymaga `--llm` lub `EVAL_SIMULATOR_LLM=1`. `--stub` ma pierwszeństwo przed env.
- Każdy przebieg używa tymczasowego konta i FakeBankClient/FakeKnowledgeClient; nie dotyka skonfigurowanego mock-banku, Raggera ani bazy kont aplikacji.
- Klucz OpenRouter tylko ze środowiska procesu; symulator nie czyta `.env`. Sentry wyłączony; istniejący eksport scores Langfuse pozostaje opcjonalny.
- Transkrypt i kolejne wypowiedzi przechodzą istniejącą redakcję sekretów/PII; dane person są syntetyczne. Redakcja regexowa nie jest gwarancją dla prawdziwych danych osobowych.
- `--stub` (offline): SC-01…SC-03/SC-06 → `StubClassifier` + rozmówca `goal_met`;
  SC-04/SC-05 (`expected=escalated`) → klasyfikator kończy trasą `escalation`.

```bash
uv run pytest eval            # testy offline (MockTransport, sieć zablokowana)
# Cienki pion (1 scenariusz, bez OpenRouter):
uv run python -m eval_simulator --scenario SC-03 --stub --name eval-02-sc03
uv run python -m eval_simulator --scenario SC-01 --stub --name eval-02-sc01
uv run python -m eval_simulator --scenario SC-02 --stub --name eval-02-sc02
uv run python -m eval_simulator --scenario SC-04 --stub --name eval-02-sc04
uv run python -m eval_simulator --scenario SC-05 --stub --name eval-02-sc05
uv run python -m eval_simulator --scenario SC-06 --stub --name eval-02-sc06
uv run python -m eval_simulator --scenario SC-03 --name eval-02-offline  # domyślnie stub
# Po lokalnym ustawieniu OPENROUTER_API_KEY, tylko przy świadomej zgodzie na koszt:
uv run python -m eval_simulator --llm --limit-usd 0.30 --max-turns 8 --name eval-02-run-1
```

Tryb LLM wykonuje rzeczywiste structured tool calls przez istniejący klient OpenRouter;
MockTransport w testach zastępuje wyłącznie granicę HTTP. Testy nie stanowią
pomiaru jakości żywego modelu. Po niepewnym koszcie raport zawiera tylko znane
`usage.cost`, a powód wskazuje zatrzymanie; nie należy traktować tego jako pełnego
rozliczenia dostawcy. Limit jest na przebieg/proces, nie trwałym limitem konta.

Kod wyjścia: `0` gdy wszystkie scenariusze `as_expected` (pass), inaczej `1`.
Raporty: `eval/simulator/reports/<name>.{json,md}` (katalog gitignored) —
JSON/MD mają lokalne `score` (1.0/0.0) i `reason` (powód pass/fail).

EVAL-03 thin (offline): `--metrics` zapisuje obok raportu
`<name>.metrics.{json,md}` z `task_success_rate`, `pass_count`, `fail_count`.
Albo tylko agregacja istniejącego raportu:

```bash
uv run python -m eval_simulator --summarize-report eval/simulator/reports/ci-eval-02-sc03.json
```


CI (job Python): po `pytest` uruchamia
`uv run python -m eval_simulator --scenario SC-03 --stub --name ci-eval-02-sc03`
(offline, bez OpenRouter).

Po zakończeniu scenariusza symulator wysyła do istniejącego trace rozmowy score
`simulation_pass`: `1.0` gdy `outcome == expected`, inaczej `0.0`. Oczekiwana
eskalacja też oznacza pass. To zgodność z oczekiwaniem scenariusza, nie weryfikacja
stanu mock-banku (`verified=false` pozostaje bez zmian). Score nie zawiera
transkryptu ani powodu błędu. Przed zakończeniem przebiegu opróżniana jest kolejka
tracera; błąd Langfuse nie zmienia wyniku symulacji.

Używane są istniejące `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST`
(domyślnie Cloud EU). Bez kompletu kluczy score jest no-op, bez sieci. Testy są
offline (MockTransport); ta zmiana nie wykonuje płatnych symulacji.
Tryb `--stub` nie odczytuje `.env`; opcjonalne klucze Langfuse przekaż jako zmienne
procesu. Brak klucza OpenRouter nie przeszkadza w wysłaniu score z przebiegu stub.
