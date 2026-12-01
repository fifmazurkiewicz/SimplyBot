# Evidence — f5-ux-polish

## Verification

| Check | Result |
|---|---|
| `npm test` focused (VoiceSettings/VoiceCall/api/App) | 67 passed |
| `npm test` full | 128 tests; 1 flaky timeout „po końcu rozmowy…” — izolowany re-run OK |
| `biome check` (touched) | clean after `--write` |
| `tsc --noEmit` | clean |
| Independent review | approve (brak blockerów) |

## Regression table

| Test | Behavior | Catches |
|---|---|---|
| VoiceSettings GET 500 | alert, brak formularza | cichy pusty form |
| VoiceSettings tempo 9 | komunikat, bez PUT | zapis poza 0.5–2 |
| VoiceSettings reset status | „Przywrócono…” | status jak po zapisie |
| App F5 clarification | „Dopytanie…”, nie „Brak źródeł” | mylący empty state F4 |
| api clarification_needed | flag + knowledge_answer | parseFinal gubi F4 |
| VoiceCall hint | label + Ustawienia → Głos | brak wskazówki trwałych prefs |

## Risks

ConversationsView admin nadal bez badge clarification — poza zakresem F5 czat/Źródła.
REV-01 allowlista voice_id nadal open (decyzja właściciela).
