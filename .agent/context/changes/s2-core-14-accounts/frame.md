# Frame — s2-core-14-accounts (CORE-14)

**Zaakceptowane przez koordynatora** (2026-11-29).

## Problem obserwowany
Bot-core i UI działają bez kont: każdy zna `conversation_id` i może czytać/dopisywać; `GET /v1/escalations` jest otwarty w local/test. D-61/D-83 wymagają osobnych kont SimplyBota i sesji przy kontrakcie tury.

## Dotknięci
Testerzy (`user`), admini jakości, bot-core, UI (`ui/`).

## Ograniczenia
- Konta osobne od Raggera (D-61); brak SSO.
- Worktree tylko `.worktrees/cursor`, branch `feat/s2-accounts`.
- Graft niedostępny (permission denied) → `rg` + docs.
- Bez force push / merge do main; draft PR → main.

## Kryteria sukcesu
1. Login+hasło (argon2), role admin/user, sesja cookie HttpOnly+SameSite, CSRF na mutacjach.
2. CLI pierwszego admina; zmiana własnego hasła; admin tworzy użytkowników.
3. Rozmowy przypisane do właściciela; user → 404 na cudze; escalations tylko admin.
4. UI: logowanie, wylogowanie, zmiana hasła, role w nawigacji (frontend-spec §3.1, §5).
5. Testy: izolacja rozmów/eskalacji, rate limit logowania, brak hasła w logach.
6. Draft PR, zielone CI.

## Założenia
- Magazyn kont: SQLite (jak mock-bank).
- Rozmowy nadal w pamięci procesu; `owner_account_id` w `Conversation` (trwałość CORE-12).
- W `local`/`test` auth zawsze wymagany dla `/v1/conversations*` i `/v1/escalations` (D-83); testy logują się helperem.
- `production` startuje tylko z ≥1 kontem (lub bootstrap hash).
