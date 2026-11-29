# Plan — s0-02-ui-chat

## Kroki

| # | Krok | Rodzaj |
|---|---|---|
| P-1 | `ui/` scaffold ręcznie (bez generatora): `package.json` (wersje dokładne), `npm install --before=2026-11-15`, `vite.config.ts` (proxy, test env), `tsconfig.json`, `biome.json`, `index.html` | ręczny |
| P-2 | TDD: testy U-1…U-10 (czerwone) | tdd |
| P-3 | `src/api.ts` (createConversation, sendTurn → async iterator zdarzeń; błędy HTTP), `src/sse.ts` (parser), `src/App.tsx` (czat), `src/styles.css` (tokeny, light/dark, focus, reduced motion) | implementacja |
| P-4 | Checki: `npm run lint`, `npm run typecheck`, `npm test`, `npm run build`; ręcznie bot-core + `npm run dev` + rozmowa (przeglądarka lub `curl` przez proxy) | weryfikacja |
| P-5 | CI: job `ui` w `.github/workflows/ci.yml` (setup-node 22, `npm ci`, lint, typecheck, test, build); Gitleaks bez zmian | ręczny |
| P-6 | Docs: `docs/installation.md`, `docs/usage.md`, `docs/development.md`, `docs/testing-strategy.md` (profil frontendu, R-13/R-14), README szybki start | ręczny |
| P-7 | Review (świeży subagent) → poprawki → commit → push → CI; roadmapa MIG-06, SH-12 Done; archiwum | review |

## Testy (Vitest + Testing Library; `fetch` podmieniony odpowiedziami jak z bot-core)

| ID | Zachowanie | Ryzyko |
|---|---|---|
| U-1 | Po starcie widać powitanie z `POST /v1/conversations` | R-13 |
| U-2 | Wysłanie pytania pokazuje wypowiedź użytkownika, potem zdania bota i źródło (tytuł + miejsce) | R-13, R-05 |
| U-3 | Fraza wypełniająca jest widoczna w trakcie i znika po odpowiedzi | R-11 |
| U-4 | Podczas wysyłania pole i przycisk są zablokowane; puste pole nie wysyła | UI states |
| U-5 | Błąd HTTP (500/404) lub sieci → komunikat `role="alert"`, pole odblokowane, można ponowić | R-11 |
| U-6 | Strumień kończy się bez `final` → komunikat o błędzie (nie wisi) | R-11, R-13 |
| U-7 | Po `end_conversation` pole zablokowane, „Nowa rozmowa” zakłada nową rozmowę | R-13 |
| U-8 | **Nadużycie:** HTML/`<script>` w zdaniu lub tytule źródła wyświetla się jako tekst, nic się nie wykonuje | R-14 (nowe) |
| U-9 | Parser SSE: zdarzenia podzielone między chunki, `\r\n`, wiele zdarzeń w jednym chunku | R-13 |
| U-10 | Kontrolki mają dostępne nazwy; Enter wysyła; log rozmowy ma `role="log"` | dostępność |

## Scenariusze zmiany (ocena robocza, do potwierdzenia przez właściciela)

| Scenariusz | Wpływ | Prawd. | Test |
|---|---|---|---|
| UI źle czyta strumień (podział chunków, brak `final`) i rozmowa „wisi” | średni | średnie | U-6, U-9 |
| **Nadużycie:** treść z dokumentu lub wypowiedzi wstrzykuje HTML/skrypt w UI | wysoki | niskie (React escapuje; ryzyko przy przyszłym markdown) | U-8 |
| Użytkownik klawiatury/czytnika ekranu nie może prowadzić rozmowy | średni | średnie | U-10 + ręczny przegląd |
| Zależność frontendu z świeżym, niezweryfikowanym wydaniem | średni | niskie | `--before` 14 dni + `npm ci` z lockiem w CI |

## Weryfikacja i dowody
`cd ui && npm ci && npm run lint && npm run typecheck && npm test && npm run build`;
ręcznie: `uv run --package bot-core uvicorn bot_core.main:app` + `npm run dev`;
`gh run watch` po pushu. Dowody w `evidence.md`.


## Uzupełnienia po plan-review (F-01…F-13, dyspozycje w `reviews/review-decisions.md`)

Dodatkowe testy: U-6b (limit czasu tury 30 s → komunikat), U-11 (bot-core wyłączony przy starcie →
alert + ponowienie), U-12 (404/409 w turze → „Nowa rozmowa”), U-13 („Nowa rozmowa” w trakcie
strumienia anuluje starą turę; zdarzenia starej rozmowy nie trafiają do nowej). U-8 i U-9 rozszerzone.
E2E: ręcznie z dowodem + fixture SSE nagrany z prawdziwego bot-core (`ui/src/test/fixtures/*.sse`).
Ręczne sprawdzenia (bez automatu): reduced-motion, cele ≥ 44 px, układ 360 px i desktop, `lang="pl"`,
nawigacja klawiaturą i fokus.
