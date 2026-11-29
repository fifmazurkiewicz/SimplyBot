# Progress — s2-core-14-accounts

**Status:** done — draft PR #9, CI zielone  
**HEAD:** `89ddbd0`  
**Zaakceptowane przez koordynatora** (frame/plan/decisions/review) — bez bramki właściciela.

## Log
- 2026-11-29: branch `feat/s2-accounts` z `origin/feat/s2-escalation`; Graft niedostępny.
- Backend: SQLite accounts/sessions, argon2, cookie+CSRF, CLI create-admin, ownership, escalations admin-only.
- UI: login/logout/ustawienia hasła, role w nawigacji.
- Testy lokalnie: 139 bot-core + 24 UI; ruff/mypy/biome/tsc OK.
- Draft PR https://github.com/fifmazurkiewicz/SimplyBot/pull/9 — CI pass (Python, UI, Gitleaks).
- Otwarte: pełny panel admina użytkowników (UI-09), trwałość rozmów (CORE-12).
