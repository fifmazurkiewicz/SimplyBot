# Evidence — f4-prompt-rules-ui

## Verification

| Check | Result |
|---|---|
| `npm test` (ui) | 124 passed (1 flaky timeout na pełnym `App.test` przy pierwszym przebiegu; izolowany re-run OK) |
| `biome check` (touched) | clean after `--write` |
| `tsc --noEmit` | clean |

## Regression table

| Test | Behavior | Catches |
|---|---|---|
| F4 admin reguły w profilu | textarea + PUT `voice_prompt` | brak pola / zapis bez promptu |
| admin prompty text/voice | globalne reguły nadal edytowalne | regresja panelu Prompty |

## Scope note

Globalne reguły text/voice już były w Ustawieniach. F4 dopina brakujący `voice_prompt` w panelu profili (API CORE-13 już je obsługiwało).
