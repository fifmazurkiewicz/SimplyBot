# Plan review — s0-02-ui-chat (MIG-06 + SH-12)

Recenzent: świeży, niezależny subagent (`plan-review`), 2026-11-29.
Przeczytane: `AGENTS.md`, `frame.md`, `research.md`, `decisions.md`, `plan.md`,
`progress.md`, `docs/api-reference.md`, ADR 0001 §2, `docs/testing-strategy.md`,
`docs/roadmap.md` (S0), `.github/workflows/ci.yml`, `.gitignore`, `.ignore`,
`services/bot-core/src/bot_core/routers/conversations.py`, `turns.py`,
`conversations.py`, `.venv/.../fastapi/sse.py`.
Graft MCP niedostępny w tej sesji (połączenie zamknięte), więc użyłem `rg`/`grep` i dokumentów.
Wersje sprawdziłem przez `npm view <pkg> version --before=2026-11-15`. Wszystkie wersje z `research.md`
się zgadzają. Peer deps i `engines` sprawdziłem przez `npm view`.

## Wynik: **REVISE**

Kierunek jest dobry i spełnia zasadę najmniejszej zmiany: bez CORS, bez frameworka CSS,
własny parser SSE, Biome, `ui/` w roocie i npm z lockiem. Plan ma jednak kilka luk.
Część wynika z faktycznego zachowania bot-core: pingi keep-alive, magazyn rozmów w pamięci
i 404 po restarcie. Część dotyczy dostępności (utrata fokusu) i repozytorium (`node_modules/`,
`lib/` w `.gitignore`). Plan nie mówi też, jak traktuje E2E, które `docs/testing-strategy.md`
przewiduje dla S0. Poprawki są małe i dają się wpisać do `plan.md` i `decisions.md`
bez zmiany podejścia. Po ich wpisaniu plan można zatwierdzić bez kolejnego pełnego review:
wystarczy, że autor sprawdzi listę F-01…F-08.

## Ustalenia

| ID | Waga | Miejsce | Ustalenie | Konkretna poprawka |
|---|---|---|---|---|
| F-01 | **Wysoka** | plan §Testy, U-9; `src/sse.ts` | `fastapi.sse` wysyła komentarz keep-alive `: ping\n\n` co 15 s bezczynności (`_PING_INTERVAL = 15.0`, `KEEPALIVE_COMMENT`). Plan nie mówi, że parser ignoruje linie komentarza. Nie mówi też nic o nieznanych typach zdarzeń: od S1 dochodzą `route: action/escalation`, a według ADR mogą dojść nowe zdarzenia. Brak reguły dla zdarzeń po `final`. | Do U-9 dopisać przypadki: linia `: ping` (także sama, między zdarzeniami); zdarzenie o nieznanej nazwie (pomijane, bez błędu); pole `data:` bez spacji po dwukropku; ostatnie zdarzenie bez końcowej pustej linii przy zamknięciu strumienia; zdarzenia po `final` (ignorowane). |
| F-02 | **Wysoka** | frame „Stany”, plan U-1/U-5 | Brakuje ścieżki błędu przy **zakładaniu rozmowy**. To najczęstsza awaria pierwszego uruchomienia: bot-core nie działa, a proxy Vite zwraca 5xx. U-5 obejmuje tylko turę. Brak też obsługi 404/409 w turze. `ConversationStore` żyje w pamięci (`OrderedDict` z limitem), więc po restarcie bot-core albo eviction każda tura dostaje 404. „Ponów” tę samą turę nigdy nie pomoże. | Dodać U-11: błąd lub brak sieci przy `POST /v1/conversations` → `role="alert"` i przycisk „Spróbuj ponownie”, który zakłada rozmowę od nowa. Dodać U-12: tura dostaje 404 lub 409 → komunikat „Rozmowa wygasła/zakończona” i „Nowa rozmowa”, a nie ponowienie tury. Ponowienie zostaje tylko dla 5xx, błędu sieci i strumienia bez `final`. |
| F-03 | **Wysoka** | plan P-3 (`api.ts`, `App.tsx`) | Plan nie mówi o anulowaniu. (a) React 19 `StrictMode` w dev uruchamia efekt dwa razy, więc w dev powstają 2 rozmowy i może się pokazać podwójne powitanie. (b) Odmontowanie albo „Nowa rozmowa” w trakcie strumienia: spóźnione zdarzenia starej rozmowy mogą trafić do nowej. (c) Strumień, który wisi bez zamknięcia (sieć, proxy), blokuje UI na zawsze, bo pingi co 15 s podtrzymują połączenie. U-6 obejmuje tylko strumień zamknięty bez `final`, a nie wiszący (R-11). | `createConversation(signal)` i `sendTurn(..., signal)` z `AbortController`; cleanup efektu wywołuje `abort()`. Wynik z przerwanego żądania jest ignorowany, a `AbortError` nie pokazuje komunikatu. Limit całej tury po stronie klienta: `AbortSignal.any([ctrl.signal, AbortSignal.timeout(N)])`, z N udokumentowanym i większym niż `BOT_CORE_TIMEOUT_FIRST_SENTENCE_S` z zapasem. Testy: U-6b (wiszący strumień → po limicie komunikat i odblokowanie, z fake timers) i U-13 (odmontowanie lub nowa rozmowa w trakcie → brak zdarzeń starej rozmowy w logu, brak ostrzeżeń React). |
| F-04 | Średnia | plan U-4; frame „Stany” | Zablokowanie pola atrybutem `disabled` w czasie wysyłania i po `end_conversation` **zabiera fokus** z aktywnego elementu (fokus wraca na `body`). Użytkownik klawiatury i czytnika ekranu traci miejsce w interfejsie po każdym Enter. To kłóci się z kryterium dostępności z AGENTS.md. | W czasie wysyłania pole tekstowe zostaje fokusowalne (`readOnly` albo wpisywanie dozwolone), a wysłanie blokuje `aria-disabled` na przycisku i strażnik w `onSubmit`. Po `end_conversation` fokus przechodzi programowo na „Nowa rozmowa”, a po założeniu nowej rozmowy wraca do pola. Do U-4/U-7/U-10 dopisać asercję `document.activeElement`. Region logu: `aria-busy` w trakcie tury. Fraza wypełniająca nie powinna być ogłaszana dwa razy, więc znika bez osobnego komunikatu. |
| F-05 | Średnia | plan P-1; `.gitignore` | `.gitignore` nie ma `node_modules/`. Ma natomiast globalne wzorce `lib/`, `build/`, `dist/` i `static/` z sekcji Python. `lib/` po cichu wykluczy np. `ui/src/lib/`, a `static/` wykluczy `ui/public/static/`. `dist/` (wynik Vite) jest już ignorowany, i dobrze. | P-1: dopisać `node_modules/` (oraz `ui/*.tsbuildinfo` i `ui/coverage/`, jeśli powstaną). W planie zapisać zakaz katalogów `lib/` i `static/` w `ui/` albo dodać `!ui/src/lib/`. Sprawdzenie po scaffoldzie: `git status --ignored ui` i `git check-ignore -v` na plikach źródłowych. |
| F-06 | Średnia | plan §Testy; `docs/testing-strategy.md` §3/§5, R-13 | Strategia mówi „E2E: tura z UI w S0” i „smoke UI w CI frontendu” (R-13). Plan ma testy na ręcznie napisanych odpowiedziach `fetch` i ręczną rozmowę. Nic automatycznie nie wiąże fixture'ów UI z rzeczywistym wyjściem bot-core, więc zmiana kontraktu (R-13) przejdzie przez CI UI niezauważona. | Zapisać decyzję w `decisions.md`: w S0 E2E jest **ręczny**, z dowodem w `evidence.md` (bot-core + `npm run dev` + rozmowa z cytatem, `filler` widoczny przed zdaniami, czyli proxy nie buforuje). Playwright odrzucony w S0 (przeglądarki w CI, YAGNI). Fixture SSE dla testów UI **nagrać** z prawdziwego bot-core (`curl -N` przez proxy, komenda w planie) zamiast pisać ręcznie. Wyzwalacz ponownej oceny: pierwsza zmiana kontraktu tury (S1 CORE-02/08) albo VA-02. Zaktualizować wiersz E2E i R-13 w strategii. |
| F-07 | Średnia | plan U-8; scenariusz nadużycia (wpływ wysoki) | Wpływ wysoki według AGENTS.md wymaga testu scenariusza wraz z przypadkami brzegowymi. U-8 obejmuje zdanie i tytuł. Pomija `locator`, frazę `filler` i **echo wypowiedzi użytkownika**, czyli najprostszy wektor. Brakuje też blokady regresji „przyszły markdown”, którą sam plan wskazuje jako źródło ryzyka. | U-8: ładunki `<img src=x onerror=...>` i `<script>` w `sentence`, `filler`, `title`, `locator` i w tekście użytkownika. Asercja: tekst widoczny dosłownie, w DOM brak elementów `img`/`script`, a szpieg na `window` nie został wywołany. W `biome.json` włączyć regułę `security/noDangerouslySetInnerHtml` jako `error` (jest w `recommended`; zapisać to jawnie). Do `decisions.md` dopisać, że renderowanie markdown wymaga osobnej decyzji i sanitizera. |
| F-08 | Średnia | plan P-5; `ci.yml` | Plan CI to tylko „setup-node 22”. `jsdom@31.0.1` wymaga `node ^22.22.2` (`engines`), a `vitest@5.1.2` wymaga `^22.12.0`. Plan nie pinuje wersji Node, nie ustawia cache ani `working-directory`, nie ma limitu czasu i nie wymienia formatu jako osobnego kroku. | Job `ui`: `defaults.run.working-directory: ui`; `actions/setup-node@v4` z `node-version-file: ui/.nvmrc` (`22.23.2`, to samo lokalnie), `cache: npm`, `cache-dependency-path: ui/package-lock.json`. Kroki `npm ci`, `npx biome ci .` (lint i format bez zapisu), `npm run typecheck`, `npm test` (`vitest run`, bez watch), `npm run build`. `timeout-minutes: 10`. Uprawnienia dziedziczą `contents: read` z góry pliku, bez nowych. W `package.json` dodać `"engines": {"node": ">=22.22.2"}` i `"private": true`. Tymczasowego triggera na `rebuild/bank-voicebot` nie ruszać (SH-13). |
| F-09 | Niska | `research.md`, P-1 | `@testing-library/react@16.3.3` ma peer `@testing-library/dom ^10`, a lista wersji go pomija (npm doinstaluje go sam, bez pinu w `package.json`). `vite.config.ts` przy `tsc` może wymagać `@types/node` (opcjonalny peer vite i vitest). `typescript@7.0.2` to nowa, natywna linia: część starych opcji `tsconfig` może nie działać. | Dodać `@testing-library/dom` `10.4.2` jako dokładną devDependency. `@types/node` dodać tylko wtedy, gdy `tsc` tego wymaga (z `--before`). W `decisions.md` zapisać fallback: jeśli TS 7 sprawia problemy z Vite lub Vitest, wybrać najnowszą 5.x/6.x sprzed 14 dni, bez obchodzenia błędów. Konfiguracja testów: `defineConfig` z `vitest/config` albo `/// <reference types="vitest/config" />`. |
| F-10 | Niska | łańcuch dostaw npm | `--before` przy instalacji i `npm ci` z lockiem w CI to dobre zabezpieczenia. Brakuje kroku przeglądu skryptów instalacyjnych i kontroli integralności. | Po `npm install` w P-1 zapisać w `evidence.md` wynik `npm ls --all` (drzewo) i listę pakietów z `install`/`postinstall` (`npm query ':attr(scripts, [postinstall])'`). W CI rozważyć `npm audit signatures` (tani, bez nowej zależności). `npm audit` nie blokuje CI w S0, tylko trafia do dowodu. Komendę `npm install --before=...` zapisać w `docs/development.md` jako jedyny sposób dodawania zależności. |
| F-11 | Niska | plan U-4; walidacja | Kontrakt: `text` ma 1…2000 znaków po przycięciu, inaczej 422. Plan testuje tylko puste pole. | `maxLength={2000}` na polu, przycięcie przed wysłaniem. Do U-4 dopisać przypadek z samymi spacjami (nie wysyła). 422 obsłużyć ogólnym komunikatem błędu, bez pokazywania treści odpowiedzi serwera. Przed parsowaniem sprawdzać `response.ok` i `content-type: text/event-stream`, bo proxy Vite przy wyłączonym bot-core zwraca nie-SSE. |
| F-12 | Niska | P-6/P-7 dokumentacja | Brak jawnych zapisów: (a) diagramy Archify już pokazują UI → bot-core, więc plan powinien stwierdzić „bez zmian diagramów”, zamiast to pomijać (AGENTS: Archify dla nowego przepływu); (b) widok `docs/roadmap-kanban.html` trzeba zaktualizować po `roadmap.md`; (c) przebudowa Graft po zmianie (`graft check`/`build`); (d) Sentry dla UI: luka gotowości produkcyjnej do SH-09, którego opis dotyczy dziś tylko „punktów wejścia” serwisów; (e) w produkcji ścieżki względne `/v1` wymagają rewrite'u Vercel albo CORS, czyli konsekwencja dla deployu (poza S0). | Dopisać do P-6/P-7: „diagramy bez zmian (overview/track-a już zawierają UI)”, aktualizację kanbanu po roadmapie, `graft check`/`build` przed archiwum, wpis w `docs/api-reference.md` lub `development.md`, że UI w S0 nie ma Sentry (SH-09 obejmie też `ui/`), oraz notę o same-origin dla przyszłego deployu. Dodać `ui/` do `docs/development.md` (układ repo, porty: 5173). |
| F-13 | Niska | plan, ponowienie tury | „Możliwość ponowienia” nie mówi, co się dzieje z tekstem i częściowymi zdaniami po awarii w trakcie strumienia. | Ustalić: przy błędzie tekst użytkownika wraca do pola, częściowe zdania bota zostają w logu z dopiskiem „(przerwane)”, a ponowienie wysyła turę od nowa. Pokryć to w U-5/U-6. |

## YAGNI — czego nie robić w S0 (potwierdzam i doprecyzowuję)

- Bez Playwright i testów wizualnych, bez bibliotek SSE, stanu (Redux/Zustand), routera
  i komponentów UI.
- Bez markdown w treściach bota (kontrakt: zdania bez markdown), bez linków w cytatach.
- Bez CORS w bot-core, bez CSP i nagłówków bezpieczeństwa: należą do deployu, poza zakresem.
  Do zanotowania przy deployu.
- Bez historii rozmów w `localStorage` (dane rozmowy, GDPR; podgląd dochodzi w S2).
- Bez `/interrupt` i barge-in (S3), bez wyboru persony i profilu.
- Bez logowania treści rozmów w `console` (prywatność). Błędy pokazywać stałymi komunikatami.

## Kryteria bez testu (do uzupełnienia w planie)

| Kryterium z frame | Stan | Uzupełnienie |
|---|---|---|
| `prefers-reduced-motion`, widoczny fokus, cele ≥ 44 px, responsywność | brak testu automatycznego, jsdom tego nie zmierzy | jawnie **ręcznie**: lista kontrolna w `evidence.md` (Tab przez całą stronę, szerokość 360 px, tryb reduced-motion w DevTools, ciemny i jasny motyw) |
| Strumieniowanie widoczne na żywo przez proxy | tylko ręcznie | dowód ręczny z F-06 |
| CI zielone | `gh run watch` | ID runu w `evidence.md` i w roadmapie |
| Dostępne nazwy, `role="log"` | U-10 | dopisać `lang="pl"` w `index.html` i `<title>` |

## Praca ręczna vs automatyczna (wymagana przed zatwierdzeniem)

Plan ma podział w kolumnie „Rodzaj”, ale P-4 łączy pracę automatyczną z ręczną. Proponuję:

- **Automatycznie (lokalnie i w CI):** `cd ui && npm ci && npx biome ci . && npm run typecheck && npm test && npm run build`.
  Do dowodu: wynik i liczba testów z ID U-*.
- **Ręcznie (właściciel lub implementer):** `uv run --package bot-core uvicorn bot_core.main:app --host 127.0.0.1 --port 8000`
  (komenda jak w `docs/usage.md`; pamiętać o znanym ograniczeniu z lokalnym `.env` z `production`)
  i `cd ui && npm run dev`. Scenariusze: pytanie wiedzowe z cytatem, „dziękuję”,
  „do widzenia” (koniec i „Nowa rozmowa”), bot-core wyłączony przy starcie (F-02),
  restart bot-core w trakcie (404, F-02), lista kontrolna dostępności. Wynik w `evidence.md`.
- **Po pushu:** `gh run list --branch rebuild/bank-voicebot -L 1` i `gh run watch <id>`. Oba joby
  (`gitleaks`, `python`) oraz nowy `ui` muszą być zielone.
- **Oceny ryzyk:** R-14 i scenariusze zmiany potwierdza właściciel (W-2). Do potwierdzenia
  głębokość testów się nie obniża, co plan poprawnie zaznacza.

## Ocena mapy ryzyk

- „UI źle czyta strumień”: średni/średnie, test fokusowy wystarczy, ale po F-01/F-03 (pingi, wiszący strumień).
- Nadużycie XSS: wysoki/niskie. Wysoki wpływ wymaga pełnego testu behawioralnego z przypadkami
  brzegowymi (F-07). Ocena „niskie” jest uzasadniona escapowaniem w React i regułą Biome.
- Dostępność: średni/średnie. U-10 plus ręczna lista. Dodać fokus (F-04).
- Zależności: średni/niskie. Uzasadnienie jest w porządku. Dodać dowód z F-10.
- Brakujący scenariusz: **bot-core niedostępny lub po restarcie** (pierwsze uruchomienie, magazyn
  w pamięci). Wpływ średni, prawdopodobieństwo wysokie lokalnie, więc test F-02 jest wymagany.

## Kontrakt

Zmiana nie dotyka kontraktu bot-core (bez CORS, bez zmian routerów). UI konsumuje kontrakt z
`docs/api-reference.md` zgodnie z opisem. Uwierzytelnienie z ADR 0001 §2 odkłada D-83 (S0 bez kont,
tryb `local`/`test`). UI nie powinien zakładać, że `conversation_id` jest sekretem ani że rozmowa
przetrwa restart. Typy zdarzeń w `api.ts` mają odpowiadać tabeli z `api-reference.md`, a pola
`intent`/`route` UI w S0 tylko przekazuje i niczego od nich nie uzależnia (`intent` w S0 jest tymczasowy).

## Dyspozycje

Każde ustalenie F-01…F-13 wymaga wpisu w `reviews/review-decisions.md` (AGENTS.md), a potem
aktualizacji widoku pochodnego. `Skip` wymaga zgody właściciela, uzasadnienia i wyzwalacza
ponownej oceny.
