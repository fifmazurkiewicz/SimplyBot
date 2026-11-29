# Decisions — s0-02-ui-chat

| Wybór | Dlaczego | Odrzucone |
|---|---|---|
| Katalog `ui/` w roocie | `services/*` to glob uv workspace; katalog bez `pyproject.toml` psuje uv (lekcja MIG-01 REV-002) | `services/ui` |
| npm + `package-lock.json`, wersje dokładne, instalacja z `--before` (14 dni) | spójne z `exclude-newer` w uv; Node jest już w środowisku | pnpm/yarn (nowe narzędzie) |
| Biome do lint i formatu | jedna zależność zamiast ESLint + Prettier + pluginów | ESLint+Prettier |
| Czysty CSS z tokenami (`:root`), bez frameworka | brak ustalonego stacku stylów; AGENTS: nie wprowadzać konkurencyjnego systemu bez zgody | Tailwind, biblioteka komponentów |
| Własny parser SSE (~30 linii) z testami | brak zależności; obsługa podziału zdarzeń między chunki | `@microsoft/fetch-event-source` |
| Testy: Vitest + Testing Library + jsdom; `fetch` podmieniany na granicy sieci | testy zachowania widocznego dla użytkownika | testy stanu komponentów |
| Proxy Vite `/v1` → bot-core | bez CORS w bot-core w S0 | CORSMiddleware |
| Baseline UI: VARIANCE 3, MOTION 2, DENSITY 6 (AGENTS.md); `design-taste-frontend` niedostępny — zastosowane zasady z AGENTS | zgodnie z AGENTS.md | — |
