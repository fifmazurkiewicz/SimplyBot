# F1 group upload — progress

## Goal

Admin UI „Dokumenty grupy” + cienkie proxy bot-core → Ragger
`POST /v1/documents` z `group_id=simplybot`. Bez Track B.

## Status

- [x] Branch `feat/f1-group-upload-ui` od `origin/main` (worktree cursor)
- [x] `group_documents.py` (Http + Fake) + router admin
- [x] UI `GroupDocumentsView` + api client + nav
- [x] Testy pytest + Vitest
- [ ] PR + CI green + merge gdy live Ragger write key OK
