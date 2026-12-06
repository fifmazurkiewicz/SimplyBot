# F3 voice settings UI — progress

## Goal

Ekran Ustawień: profil + ElevenLabs voice ID + tempo → „Zadzwoń (Track A)”,
na kontrakcie Claude `GET/PUT/DELETE /v1/me/voice-settings`.

## Status

- [x] Branch `feat/f3-voice-settings-ui` od `origin/main` (worktree `.worktrees/cursor`)
- [x] Klient API + `VoiceSettingsPanel` w Ustawieniach (wszystkie role)
- [x] `VoiceCall` prefill z zapisanego `profile_id`
- [x] Testy Vitest (panel, App, VoiceCall)
- [x] PR #186 merged (`9808165`); live zapis wymaga backendu `feat/f3-voice-settings`

## Notes

Backend Claude jeszcze w toku w `SimplyBot-f3-voice`; UI toleruje brak endpointu
przy starcie rozmowy (fallback do domyślnego profilu katalogu).
