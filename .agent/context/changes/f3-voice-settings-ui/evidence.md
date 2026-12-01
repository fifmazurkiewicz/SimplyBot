# Evidence — f3-voice-settings-ui

## Verification

| Check | Result |
|---|---|
| `npm test` (ui) | 123 passed |
| `biome check` (touched files) | clean after `--write` |
| `tsc --noEmit` | clean |

## Regression table

| Test | Behavior | Catches |
|---|---|---|
| VoiceSettingsPanel zapis | PUT body profile/voice/rate | brak zapisu lub złe mapowanie null |
| VoiceSettingsPanel reset | DELETE czyści pola | reset nie woła API / nie czyści UI |
| App F3 Ustawienia | panel widoczny dla usera, zapis status | panel tylko admin / brak CTA |
| VoiceCall F3 profil | start.profile_id z voice-settings | ignorowanie zapisanego profilu |

## Risks

Live Settings panel wymaga zmergowanego API `/v1/me/voice-settings` (Claude F3).
Bez niego panel pokazuje błąd wczytania; „Zadzwoń” nadal działa na katalogu profili.
