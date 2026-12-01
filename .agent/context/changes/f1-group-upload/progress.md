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

## #181 — integracja po #182/#183 (2026-12-01)

- Zamiast drugiego endpointu (`/v1/admin/documents`) hardening wszedł do ścieżki #183
  (`/v1/admin/group-documents`, UI bez zmian kontraktu):
  - upload przez `ragger_upload.upload_pdf` (#182): `target=group:simplybot` zamiast `group_id`
    (Ragger F1 odrzuca oba naraz);
  - opcjonalny `RAGGER_UPLOAD_API_KEY` (write), fallback `RAGGER_API_KEY`;
  - weryfikacja `GET /v1/documents/{doc_id}` kluczem czatu → `502 wrong_group`
    (doc_id walidowany jako UUID); błąd weryfikacji tylko logowany;
  - UI: komunikat dla `wrong_group`.
- Dowody: ruff, mypy, pytest 653 passed / 1 skipped (live), Vitest 116 passed.
- Review: druga runda własna (nie niezależna).
- Otwarte: live test z prawdziwym kluczem write w Raggerze (owner).
