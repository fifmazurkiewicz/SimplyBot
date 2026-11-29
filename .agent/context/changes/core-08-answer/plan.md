# CORE-08 Implementation Plan
Spec: decisions.md. Wykonanie native w tej sesji. Zaakceptowane przez koordynatora.

- [x] Etap 0: merge classifier + persona-flow bez utraty zachowań; conftest blokuje sync/async HTTP i socket. Commit/push.
- [x] Etap 1: router używa intents/clarification_needed/confidence, zachowuje sloty jako dane, nigdy zgodę; aktywny flow ma pierwszeństwo. Testy routera, commit/push.
- [x] Etap 2: answer.py, profil domyślny, nazwany tool OpenRouter, TurnDeps i aplikacja/CLI; fake transport i SSE: fees_question z cytatem, brak dowodów, awaria, niepoprawne cytaty, injection/PII. Commit/push.
- [x] Etap 3: REV-01/02 w classifier/client, review Claude z zachowaniem oryginału, testy. Commit/push.
- [x] Etap 4: implementation-review (ta sama sesja — ujawnione), pełne pytest/ruff/mypy/build, roadmap i board, draft PR do main, sprawdzić CI.

## Ryzyka i scenariusze (docs/testing-strategy.md, ADR §3/4, D-63/71/90)
| Scenariusz | Wpływ | Prawdopodobieństwo | Głębokość |
|---|---|---|---|
| Niepoparta opłata/cytat | wysoki | średnie (nowa ścieżka) | integracja generatora z fake HTTP + SSE |
| PII/sekret w LLM przez input lub narzędzie (abuse) | wysoki | średnie | transport: payload nie zawiera syntetycznych sekretów |
| Multi-intent uruchamia akcję | wysoki | średnie | integracja router/turn, bez banku/wiedzy |
| Awaria/pusty wynik urywa turę | średni | średnie | timeout, puste wyniki, błędny tool; final zawsze |
| Test płatnie łączy się z siecią | wysoki | niskie | guard HTTP sync/async + socket, fake pozostaje sprawny |
Oceny przyjęte konserwatywnie, nie obniżają istniejących wymagań.

## Weryfikacja
Najpierw czerwone testy scenariuszy, potem minimalna implementacja. uv run pytest -q; uv run ruff check .; uv run ruff format --check .; uv run mypy; uv build --all-packages. Brak płatnego smoke bez potrzeby; limit nie jest celem wydatku.
