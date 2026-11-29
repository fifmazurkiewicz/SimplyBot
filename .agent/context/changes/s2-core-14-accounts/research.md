# Research — s2-core-14-accounts

**Źródła:** `docs/vision.md` D-61/D-83, ADR 0001, `docs/ux/frontend-spec.md` (origin/docs/ux-spec §5), `docs/testing-strategy.md` R-08, mock-bank SQLite, obecny bot-core.

## Fakty
| Fakt | Źródło |
|---|---|
| Osobne konta SimplyBota, login+hasło, admin/user | D-61 |
| Sesja przy turze; rozmowa należy do konta | D-83, ADR §2 |
| Argon2id, cookie sesji, CSRF, rate limit, CLI admin | frontend-spec §5.1–5.4 |
| Cudza rozmowa → 404; `/admin/*` → 403 | frontend-spec §2.2 |
| Escalations dziś bez auth (REV-001 local/test) | `routers/escalations.py` |
| ConversationStore w pamięci, bez owner | `conversations.py` |
| UI bez credentials / logowania | `ui/src/api.ts`, `App.tsx` |

## Opcje (ponytail)
1. **SQLite + cookie sesji w bot-core** (wybrane) — spójne z mock-bank, bez nowego serwisu.
2. Konta Raggera / SSO — odrzucone D-61.
3. JWT w localStorage — odrzucone XSS (spec §5.2).

## Luki
- Q-50 (same-origin rewrite vs CORS) — MVP: same-origin proxy Vite jak dziś.
- Pełny panel admina użytkowników (UI-09) poza zakresem — tylko API create + UI zmiana hasła/login.
