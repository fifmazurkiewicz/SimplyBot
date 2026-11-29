# Research — s0-02-ui-chat

| Fakt | Źródło |
|---|---|
| Node 22.23.2, npm 10.9.8 lokalnie | `node --version` |
| **`npm view --before` ignoruje datę** (np. vite 8.4.0 z 2026-11-26 zwrócone dla `--before=2026-11-15`) i dlatego `npm install --before` padał na ERESOLVE (przypięte wersje nie istniały przed datą). Wersje główne wybrane z pola `time` packumentów rejestru (skrypt `pick.mjs`): react/react-dom 19.3.1, @types/react 19.3.0, @types/react-dom 19.3.0, vite 8.3.8, @vitejs/plugin-react 6.3.0, typescript 7.0.2, vitest 5.1.0, @testing-library/react 16.3.3, @testing-library/dom 10.4.2, user-event 14.6.10, jest-dom 7.0.1, jsdom 31.0.1, @biomejs/biome 2.6.7. `npm install --before=2026-11-15T00:00:00Z` → 157 paczek, **0 nowszych niż granica** (skrypt `check_age.mjs` na `package-lock.json`); skrypt instalacyjny tylko `fsevents` (opcjonalny, macOS) | rejestr npm, 2026-11-29 |
| `EventSource` obsługuje tylko GET; tura to POST → `fetch` + `ReadableStream` + własny parser SSE | WHATWG / ADR 0001 §2 |
| Kontrakt zdarzeń: `filler` ≤1, `sentence` ≥1, `final` ostatni; `final.citations[{doc_id,title,locator}]`, `end_conversation`; 404/409/422 przed strumieniem | `docs/api-reference.md` |
| Brak ustalonego stylu/design systemu w repo; skill `design-taste-frontend` niedostępny w tej instalacji | `.agents/skills/` |
| Graft: graf w sync (`node .../graft check`), frontend nie istnieje — brak węzłów do analizy wpływu | graft check |
