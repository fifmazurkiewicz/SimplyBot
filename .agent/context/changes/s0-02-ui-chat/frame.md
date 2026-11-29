# Frame — s0-02-ui-chat (S0: MIG-06 + SH-12)

**Problem:** walking skeleton S0 wymaga tury z UI: dziś rozmowa z bot-core jest
możliwa tylko przez CLI i `curl`. Brakuje strony czatu i kontroli jakości
frontendu w CI.

**Kogo dotyczy:** właściciel (pierwsza rozmowa w przeglądarce), przyszły
przycisk „Zadzwoń” (S3) i podgląd rozmów (S2), które rozbudują tę samą stronę.

**Kryteria sukcesu:**
- `ui/` (React + Vite + TypeScript, port 5173) zakłada rozmowę, pokazuje powitanie,
  wysyła wypowiedź i strumieniowo pokazuje zdania bota (SSE przez `fetch`, bo
  `EventSource` nie obsługuje POST), frazę wypełniającą, źródła z `final`.
- Stany: zakładanie rozmowy, wysyłanie (blokada), błąd (komunikat + możliwość
  ponowienia), koniec rozmowy (pole zablokowane, „Nowa rozmowa”).
- Dostępność wg AGENTS.md: semantyczny HTML, etykiety, `role="log"` z
  `aria-live`, widoczny fokus, klawiatura (Enter wysyła), cele ≥ 44 px,
  `prefers-reduced-motion`, układ responsywny.
- Treści bota i cytatów renderowane wyłącznie jako tekst (bez HTML).
- Dev: proxy Vite `/v1` → `127.0.0.1:8000`; bez zmian w bot-core (bez CORS).
- CI: job frontendu — `npm ci`, lint+format (Biome), typecheck (`tsc`), testy
  (Vitest), build. Lokalnie zielone, CI zielone.

**Poza zakresem:** „Zadzwoń”/głos (S3), wybór persony i profilu, logowanie
(S2), podgląd rozmów (S2), deploy.
