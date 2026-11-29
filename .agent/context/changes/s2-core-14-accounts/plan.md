# Plan — s2-core-14-accounts (CORE-14)

> **For agentic workers:** Native execution; **zaakceptowane przez koordynatora**.

**Goal:** Konta SimplyBota w bot-core + UI logowania (D-61, D-83).

**Architecture:** SQLite accounts/sessions; Argon2id; cookie sesji + CSRF; ownership na Conversation; escalations admin-only.

**Tech Stack:** FastAPI, sqlite3, argon2-cffi, pytest, React (istniejący UI).

## Risk scenarios

| Scenariusz | Wpływ | Prawd. | Test |
|---|---|---|---|
| User czyta/dopisuje cudzą rozmowę (IDOR) | wysoki | średnie | T-idor-404 |
| User listuje eskalacje | wysoki | średnie | T-esc-admin |
| Brute-force logowania | wysoki | średnie | T-login-lockout |
| Hasło w logach / odpowiedzi | wysoki | niskie | T-no-password-logs |
| CSRF mutacja bez tokenu | wysoki | niskie | T-csrf-required |

## Tasks

### Task 1: Magazyn kont + hasła + CLI
**Files:** `accounts/{db,passwords,store,cli,__main__,__init__}.py`, `config.py`, `pyproject.toml`, `.env.example`, `docs/installation.md`

### Task 2: Sesje, CSRF, routery auth, ownership, escalations
**Files:** `accounts/{deps,router,rate_limit}.py`, `main.py`, `conversations.py`, `routers/{conversations,escalations}.py`, `api-reference.md`

### Task 3: UI login/logout/hasło/nav roli
**Files:** `ui/src/{api,App,auth,*}.tsx/ts`, `styles.css`, testy vitest

### Task 4: Testy behawioralne + review + PR
**Files:** `tests/test_accounts.py`, helper w testach, roadmap, evidence, draft PR

## Verification
`uv run pytest services/bot-core/tests -q`
`uv run ruff check/format services/bot-core && uv run mypy services/bot-core/src`
`cd ui && npm test && npm run lint && npm run typecheck`
