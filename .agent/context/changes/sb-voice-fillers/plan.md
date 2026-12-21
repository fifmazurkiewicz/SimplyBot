# SB voice fillers

## Cel i kryteria akceptacji

Źródło: zgłoszenie właściciela `[P1] SB-voice-fillers` z 2026-12-21.

- Rozmowa głosowa używa puli 8–12 krótkich polskich fraz oczekiwania.
- Ta sama fraza nie pada dwa razy z rzędu w jednej rozmowie.
- Szybka odpowiedź (istniejący próg `filler_after_s`, domyślnie 700 ms) nie emituje fillera.
- Emitowana fraza należy do jawnej puli.
- Sprawdzamy standardowy gateway i Gemini Live; Live korzysta ze wspólnej tury, ale nie odtwarza
  zdarzenia pośredniego, bo odpowiedź narzędzia trafia do modelu dopiero po zakończeniu tury.

## Zakres i decyzja

Najmniejsza spójna zmiana: pula i wybór w `responder`, ostatnia fraza jako stan obiektu
`Conversation`, wybór w istniejącym punkcie emisji `run_turn`. Bez zmian API, konfiguracji,
UI i architektury. Losowanie wyklucza tylko bezpośrednio poprzednią frazę, więc zachowuje
naturalną różnorodność bez utrzymywania historii całej puli.

## Scenariusze ryzyka

| Scenariusz | Wpływ | Prawdopodobieństwo | Test |
|---|---|---|---|
| Powtarzany filler irytuje rozmówcę i obniża jakość rozmowy | średni | wysokie (zgłoszony incydent: 4 powtórzenia) | kilka wolnych tur w tej samej rozmowie, bez identycznych sąsiadów |
| Bot mówi filler mimo szybkiej odpowiedzi | średni | średnie | szybka odpowiedź głosowa bez `filler` |
| Bot mówi tekst spoza zatwierdzonej puli | niski | średnie | każda wyemitowana fraza należy do puli |

Oceny są konserwatywne i nie obniżają głębokości testów; właściciel wprost zażądał wszystkich
trzech testów behawioralnych.

## Weryfikacja

- ukierunkowany pytest dla fillera i Gemini Live,
- pełny `uv run pytest`,
- `uv run ruff check .` i `uv run ruff format --check .`,
- implementation review względem `origin/main`, commit, push, PR do `main`, kontrola CI.
