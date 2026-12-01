# progress — f4-prompt-rules-ui

## Goal

Admin Settings: podgląd/edycja reguł odpowiedzi (`voice_prompt`) w profilu bota;
globalne prompty text/voice już były w „Prompty odpowiedzi”.

## Stages

- [x] Branch `feat/f4-prompt-rules-ui` od `origin/main` (worktree)
- [x] UI: textarea reguł w `AdminBotProfilesPanel` + hinty
- [x] fakeServer: persist PUT bot-profiles
- [x] Test F4 + docs installation
- [x] Verify (`npm test` 124 passed; second-pass review w tej samej sesji — nie niezależny)
- [ ] PR + merge
