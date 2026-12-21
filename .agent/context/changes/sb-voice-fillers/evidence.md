# Evidence — SB voice fillers

## Kontekst

- `services/bot-core/src/bot_core/config.py`: domyślny `filler_after_s=0.7`.
- `services/bot-core/src/bot_core/turns.py`: jedyny produkcyjny punkt emisji `TurnEvent("filler")`.
- standardowy gateway przekazuje zdarzenie do TTS; endpoint Gemini Live konsumuje tę samą turę,
  ale zwraca modelowi dopiero końcowy `answer` i nie odtwarza pośredniego fillera.
- Graft check nie zakończył się wynikiem; orientację wykonano wąskimi zapytaniami `rg`.

## Tabela regresji

| Test | Chronione zachowanie | Regresja, którą wykrywa | Zmiana powodująca błąd |
|---|---|---|---|
| `test_voice_fillers_never_repeat_consecutively_in_one_conversation` | brak identycznych sąsiadów w jednej rozmowie | irytujące powtórzenie | brak/wyzerowanie stanu per rozmowa albo losowanie z pełnej puli |
| `test_voice_filler_is_selected_from_the_approved_pool` | filler jest jednym z 10 zatwierdzonych tekstów | niekontrolowany lub stary tekst | emisja stałej spoza `VOICE_FILLERS` |
| `test_fast_voice_answer_has_no_filler` | szybka odpowiedź nie ma fillera | zbędna fraza przed natychmiastową odpowiedzią | bezwarunkowa emisja przed oczekiwaniem na wynik |

## Weryfikacja

- `uv run pytest services/bot-core/tests/test_voice_filler_and_pending.py services/bot-core/tests/test_voice_live.py -q`: **24 passed**.
- Po scaleniu najnowszego `origin/main`, `uv run pytest`: **992 passed, 2 skipped** (live Ragger bez poświadczeń; płatny ElevenLabs smoke bez klucza), 2 znane ostrzeżenia.
- `uv run ruff check .`: **passed**.
- `uv run ruff format --check .`: **543 files already formatted**.
- `git diff --check`: **passed**.
- Vitest: nie uruchamiano, ponieważ UI nie zostało zmienione.

## Pozostałe ryzyko

Gemini Live konsumuje wspólną turę bot-core, ale jego synchroniczny endpoint narzędzia zwraca
modelowi tylko wynik końcowy. Nie odtwarza fillera po zakończeniu oczekiwania, co spełnia zasadę,
że szybka/już gotowa odpowiedź nie jest poprzedzana opóźnioną frazą. Zmiana protokołu Live nie
wchodzi w zakres tego zgłoszenia.
