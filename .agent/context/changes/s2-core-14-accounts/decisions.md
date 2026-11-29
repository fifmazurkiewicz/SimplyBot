# Decisions — s2-core-14-accounts

**Zaakceptowane przez koordynatora.**

| ID | Decyzja | Rationale |
|---|---|---|
| C-01 | SQLite `accounts` + `sessions` + `login_attempts` w bot-core | Jak mock-bank; bez osobnego auth serwisu |
| C-02 | Argon2id przez `argon2-cffi` (OWASP defaults) | Spec §5.1 |
| C-03 | Cookie `sb_session` (HttpOnly, SameSite=Lax; Secure gdy `SESSION_COOKIE_SECURE`) | `__Host-` wymaga Secure — w local bez Secure |
| C-04 | CSRF: cookie `sb_csrf` + nagłówek `X-CSRF-Token` na mutacjach (poza login) | Spec §5.2 |
| C-05 | Auth wymagany na `/v1/conversations*` i `/v1/escalations`; `/health` i login publiczne | D-83 |
| C-06 | Cudza rozmowa / nieistniejąca → 404; non-admin na escalations → 403 | Spec §2.2 |
| C-07 | CLI `python -m bot_core.accounts create-admin` | Spec §5.4; bez sekretu w repo |
| C-08 | UI: stan login/chat/settings bez react-router w tym PR | Ponytail; router w UI-07 pełnym jeśli potrzeba |
| C-09 | production: start tylko gdy jest ≥1 konto | Zastępuje dotychczasowy hard-fail „bez kont” |
