# Evidence — s0-02-ui-chat (2026-11-29, macOS arm64, Node 22.23.2, npm 10.9.8)

## Łańcuch dostaw
- `npm view --before` ignoruje datę → wersje główne wybrane z pola `time` rejestru; `npm install --before=2026-11-15T00:00:00Z`.
- `check_age.mjs` na `package-lock.json`: **157 paczek, 0 nowszych niż 2026-11-15**, 0 bez daty.
- Skrypty instalacyjne: tylko `fsevents@2.3.3` (opcjonalny, macOS).
- `npm audit signatures`: 44 paczki z zweryfikowanymi atestacjami (także w CI).
- Drzewo główne: biome 2.6.7, @testing-library/{dom 10.4.2, jest-dom 7.0.1, react 16.3.3, user-event 14.6.10}, @types/react 19.3.0, @types/react-dom 19.3.0, @vitejs/plugin-react 6.3.0, jsdom 31.0.1, react/react-dom 19.3.1, typescript 7.0.2, vite 8.3.8, vitest 5.1.0.

## Kontrole
| Kontrola | Wynik |
|---|---|
| TDD | przed implementacją: 2 pliki testów czerwone (brak modułów) → 17 passed |
| `npx biome ci .` | czysto (po `biome migrate`: `preset`; CSS uporządkowany) |
| `npm run typecheck` (TS 7.0.2) | czysto; plan B (TS 5.x) niepotrzebny |
| `npm test` | 17 passed (13 UI + 4 parser) |
| `npm run build` | OK (JS 225 kB / 70.9 kB gzip, CSS 2.8 kB) |
| Mutacja: `dangerouslySetInnerHTML` w wiadomości | U-8 czerwony + Biome `noDangerouslySetInnerHtml` błąd |
| Mutacja: bez przerywania tury przy odmontowaniu | U-13 czerwony |
| Python bez regresji | `uv run pytest` 40 passed |

## Ręczne E2E
bot-core (`uvicorn` 127.0.0.1:8000) + `npm run dev` (127.0.0.1:5173):
`GET /` → `<html lang="pl">`, tytuł „SimplyBot — czat”; `POST /v1/conversations` i tura przez proxy Vite →
`content-type: text/event-stream`, `sentence`, `sentence`, `final`.
**Nie sprawdzono w prawdziwej przeglądarce** (klikanie, czytnik ekranu, 360 px, reduced-motion, 44 px) —
do ręcznego przeglądu właściciela; reguły są w CSS (`--tap: 44px`, `:focus-visible`, `prefers-reduced-motion`,
`prefers-color-scheme`).

## Fixture'y SSE
`ui/src/test/fixtures/turn-{knowledge,goodbye,no-evidence}.sse` nagrane z bot-core:
`uv run python -c` z `TestClient(create_app(Settings(_env_file=None, environment="test")))` — POST rozmowy i tury, zapis `response.text`.

## Tabela regresji
| Test | Chroni przed |
|---|---|
| U-1 | brak powitania |
| U-2 | brak odpowiedzi/źródła w UI (R-05, R-13) |
| U-3 | filler nie pokazany / nie znika (R-11) |
| U-4 | wysyłanie pustej wiadomości lub podwójne wysłanie |
| U-5 | błąd serwera blokuje czat / gubi wiadomość |
| U-6 | strumień bez `final` wisi; przerwane zdania nieoznaczone (F-13) |
| U-6b | zawieszona tura (pingi bez końca) blokuje UI |
| U-7 | rozmowa po pożegnaniu przyjmuje dalsze wiadomości; fokus |
| U-8 | XSS przez treść bota, źródła lub echo (R-14) |
| U-10 | brak dostępnych nazw / ogłaszania logu |
| U-11 | wyłączony bot-core = biała strona |
| U-12 | wygasła rozmowa (404/409) ponawiana w kółko |
| U-13 | zdarzenia starej rozmowy w nowej; niezamknięte żądanie |
| parser ×4 | podział chunków, CRLF, `: ping`, UTF-8 w środku znaku |
