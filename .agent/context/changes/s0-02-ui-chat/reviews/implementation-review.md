# Implementation review — s0-02-ui-chat (MIG-06 + SH-12)

Recenzent: świeży, niezależny subagent (`implementation-review`), 2026-11-29. Kodu nie edytowałem.
Baza: HEAD `dbd5a4d` na `rebuild/bank-voicebot`, zmiany niezacommitowane. Zakres: `ui/**`,
`.github/workflows/ci.yml` (job `ui`), `.gitignore`, `README.md`,
`docs/{installation,usage,development,testing-strategy}.md` i ten katalog. Plik `.ignore` w roocie
pochodzi z Grafta, więc go nie oceniałem.
Graft MCP był niedostępny (połączenie zamknięte), dlatego korzystałem z `rg`/`grep` i dokumentów.

## Wynik: **REVISE**

Implementacja jest mała, czytelna i zgodna z kontraktem tury. Przeszła wszystkie lokalne kontrole.
Łańcuch dostaw sprawdziłem niezależnie i jest czysty. Do poprawy są trzy ustalenia średniej wagi:
- fokus ginie po „Nowa rozmowa” i po „Spróbuj ponownie” (dyspozycja F-04 jest wykonana tylko częściowo);
- testy parsera nie obejmują przypadków, które dyspozycja F-01 deklaruje jako pokryte, a nieznane
  zdarzenie z danymi, które nie są JSON-em, przerywa turę;
- statusy w roadmapie rozjeżdżają się z `progress.md`.

Pozostałe ustalenia mają niską wagę.

## Ustalenia

### Średnie

**R-01: fokus ginie przy ponownym montowaniu czatu.** `ui/src/App.tsx:36`, `:152`, `:185`.
Przycisk „Nowa rozmowa” (w nagłówku) i przycisk „Spróbuj ponownie” leżą wewnątrz `<Chat key={session}>`.
Kliknięcie montuje całe drzewo od nowa. Kliknięty przycisk znika, a fokus spada na `body`.
F-04 wymaga, żeby fokus po założeniu nowej rozmowy wracał do pola. Tak się nie dzieje, a test U-7
sprawdza tylko fokus na „Nowa rozmowa” po pożegnaniu. Użytkownik klawiatury lub czytnika ekranu po
każdym restarcie musi przejść Tabem całą stronę od początku.
*Poprawka:* wynieść nagłówek z przyciskiem „Nowa rozmowa” do `App`, poza element z `key`. Czat po
ponownym montowaniu (`session > 0`) przenosi fokus na pole, gdy `phase` zmienia się na `"ready"`.
Do testów U-7 i U-11 dopisać: po kliknięciu i po pojawieniu się powitania
`expect(input).toHaveFocus()`. Do U-4 dopisać, że po Enter fokus zostaje w polu (`readOnly`).

**R-02: F-01 nie jest w pełni zrealizowany. Parser nie jest odporny na nieznane zdarzenia.**
`ui/src/sse.ts:42`, `ui/src/api.ts:65`, `ui/src/sse.test.ts`.
Dyspozycja F-01 mówi „U-9 rozszerzone”, ale w testach brakuje czterech przypadków:
- nieznane zdarzenie pominięte bez błędu;
- zdarzenia po `final` zignorowane;
- `data:` bez spacji po dwukropku;
- ostatni blok bez końcowej pustej linii odrzucony przy EOF.

Sam kod obsługuje trzy z nich. Sprawdziłem to skryptem na prawdziwym `sse.ts`.
`readSse` wywołuje jednak `JSON.parse` dla **każdego** bloku, zanim `api.ts` odfiltruje typ zdarzenia.
Przykład: `event: x\ndata: hello` rzuca `SyntaxError`, a tura kończy się błędem. To przeczy zasadzie
zgodności w przód z F-01 (komentarz w `api.ts:70`). Podobny problem: `data: null` w `sentence` daje
`TypeError` w `api.ts:65`.
*Poprawka:* `readSse` zwraca `data` jako surowy string. `api.ts` parsuje JSON tylko dla `filler`,
`sentence` i `final` i sprawdza, czy `text` jest stringiem. Dodać cztery testy wymienione wyżej oraz
test „nieznane zdarzenie z danymi, które nie są JSON-em, nie przerywa tury”.

**R-03: statusy w roadmapie nie zgadzają się z rekordem wykonania.** `docs/roadmap.md:64–65`
i `docs/roadmap-kanban.html`.
W roadmapie MIG-06 ma status `Ready`, a SH-12 `Planned`. W `progress.md` kroki P-1…P-6 mają `Done`,
a P-7 `In progress`. Skill `implementation-review` każe w takim przypadku wydać wynik revise.
*Poprawka:* ustawić MIG-06 i SH-12 na `In progress`, a po zielonym CI na `Done` z ID runu, zgodnie
z P-7. Potem wygenerować tablicę od nowa.

### Niskie

**R-04: brak `aria-busy` w logu (F-04, częściowo).** `ui/src/App.tsx:158`, `:113`.
F-04 zakładał `aria-busy` w czasie tury, a w kodzie go nie ma. Kolejne zdania są doklejane do tego
samego węzła tekstowego `<p>`. Czytniki mogą przez to czytać całą odpowiedź od nowa po każdym zdaniu.
*Poprawka:* `aria-busy={phase === "sending"}` na `<ol role="log">` albo każde zdanie jako osobny
`<span>`, żeby czytnik ogłaszał tylko dopisany fragment. Zachowanie z czytnikiem ekranu sprawdzić
ręcznie (lista w `evidence.md`).

**R-05: CRLF rozcięty między chunkami gubi zdarzenie.** `ui/src/sse.ts:16`.
Gdy chunk kończy się na `\r`, a następny zaczyna od `\n`, normalizacja tworzy dwie końcówki linii.
Parser widzi wtedy pustą linię i kończy blok za wcześnie. Skrypt to potwierdza: pole `event` przepada,
a dane trafiają jako `message`. Bot-core wysyła dziś `\n`, więc w S0 problem się nie ujawnia. Test
„CRLF” dzieli jednak strumień w innym miejscu i tego przypadku nie pokrywa.
*Poprawka:* jeśli bufor kończy się na `\r`, zostawić ten znak do następnego chunka i dopiero potem
normalizować. Dodać test z podziałem `'…\r' | '\n…'`.

**R-06: fake timers nie są przywracane, gdy test padnie.** `ui/src/App.test.tsx:123–131`.
`vi.useRealTimers()` stoi na końcu testu U-6b. Jeśli asercja przed nim zawiedzie, sztuczne zegary
przeciekną do następnych testów i wywołają niestabilne błędy.
*Poprawka:* `afterEach(() => vi.useRealTimers())` w `src/test/setup.ts`.

**R-07: U-8 nie sprawdza skutecznie wektora `filler`.** `ui/src/App.test.tsx:154–174`.
Asercje DOM wykonują się po odpowiedzi, kiedy fraza wypełniająca jest już wyczyszczona. Szpieg
`window.__xss` nie może zawieść, bo jsdom nie wykonuje `onerror` ani skryptów wstawionych przez
`innerHTML`. Rzeczywistą wyrocznią jest brak elementów `img`/`script`.
*Poprawka:* zatrzymać strumień po `filler`, tak jak w U-3. Sprawdzić, że `status` ma dosłowny tekst
ładunku i `status.querySelector("img")` zwraca `null`. W komentarzu zaznaczyć, że wyrocznią jest DOM,
a nie szpieg.

**R-08: U-12 pokrywa tylko 404.** `ui/src/App.test.tsx:203`.
Kontrakt ma też `409` (rozmowa zakończona), a dyspozycja F-02 wymienia oba kody.
*Poprawka:* `it.each([404, 409])`. Przy okazji: w fazie `expired` placeholder nadal podpowiada
przykładowe pytanie (`App.tsx:204`), choć mógłby informować o stanie, tak jak przy `ended`.

**R-09: log nie przewija się do najnowszej wiadomości.** `ui/src/styles.css:87–141`.
Łańcuch `min-height` sprawia, że `.log` rośnie razem z treścią, więc `overflow-y: auto` nigdy nie
działa. Nic też nie przewija widoku do nowej odpowiedzi. Przy dłuższej rozmowie pole i odpowiedź
wychodzą poza ekran, szczególnie na szerokości 360 px.
*Poprawka:* `.app { height: 100dvh }`, `.chat, .log { min-height: 0 }`, a po zmianie `messages`
przewinąć ostatni element do widoku (bez animacji przy `prefers-reduced-motion`). Sprawdzić ręcznie
na 360 px.

**R-10: możliwy zduplikowany klucz React w źródłach.** `ui/src/App.tsx:169`.
`key={c.doc_id}` się powtórzy, gdy dwa cytaty pochodzą z tego samego dokumentu (różne `locator`),
czego można się spodziewać od RAG w S1.
*Poprawka:* `key={`${c.doc_id}:${c.locator}`}`.

**R-11: `engines` słabsze niż w F-08.** `ui/package.json:7`.
Jest `">=22"`, a F-08 wymaga `">=22.22.2"` (`jsdom@31` deklaruje `^22.22.2`).
*Poprawka:* `"node": ">=22.22.2"`.

**R-12: luki w dokumentacji.**
(a) `docs/development.md` odsyła do `.agent/context/archive/s0-02-ui-chat/evidence.md`, czyli do
ścieżki, która jeszcze nie istnieje. `evidence.md` podaje tylko opis „`uv run python -c` z
`TestClient(...)`”, bez komendy, którą da się uruchomić.
(b) Limit tury 30 s (`App.tsx:5`, F-03: „N udokumentowane”) nie jest opisany w `docs/`.
(c) Fixture `turn-no-evidence.sse` jest importowany, ale żaden test go nie używa.
*Poprawka:* wpisać do `docs/development.md` dokładną komendę lub skrypt nagrywania fixture'ów. Dodać
zdanie o limicie 30 s w `docs/usage.md` albo `docs/api-reference.md`. Fixture `turn-no-evidence`
wykorzystać w teście „odpowiedź bez źródeł nie pokazuje listy »Źródła«” albo go usunąć.

### Informacyjne (bez rekordu)

- Kontrakt: `api.ts` odpowiada `docs/api-reference.md` (zdarzenia, 404/409/422 przed strumieniem,
  `final` ostatni). Pola `intent` i `route` są tylko przekazywane. Komunikaty błędów są stałe, bez
  treści odpowiedzi serwera. Brak `console.*` i `localStorage`. `conversationId` przechodzi przez
  `encodeURIComponent`.
- Asynchroniczność w `App.tsx` jest poprawna:
  - remount przez `key` z `AbortController` przerywa żądania starej rozmowy;
  - `catch` pomija przerwanie, które nie wynika z limitu czasu;
  - `setState` po odmontowaniu w React 19 nic nie robi;
  - `StrictMode` w dev przerywa pierwsze `POST /v1/conversations`, przy czym bot-core może je
    zdążyć przyjąć (pusta rozmowa w ograniczonym magazynie, nieszkodliwe);
  - wyścig limit czasu kontra `final` jest zamknięty przez `clearTimeout` w `finally`;
  - limit 30 s obejmuje całą turę, co przy strumieniowaniu LLM w S1 może wymagać ponownej oceny
    (`timeout_first_sentence_s` wynosi dziś 4 s).
- `readSse` w `finally` wywołuje tylko `releaseLock()`, bez `cancel()`. Po `final` serwer i tak
  zamyka połączenie, a przy przerwaniu robi to `abort`, więc w S0 nie ma wycieku.
- XSS: cała treść trafia do DOM jako węzły tekstowe. Biome `noDangerouslySetInnerHtml` = error.
- Kontrast tokenów (szacunek WCAG): tekst wyciszony 5,9:1 (jasny) i ok. 7,9:1 (ciemny), akcent na
  przycisku 6,1:1, kolor fokusu względem tła ok. 4,3:1, czyli powyżej 3:1 dla elementów
  nietekstowych. `:focus-visible` 3 px. Cele mają min. 44 px (`--tap`). Jedyna animacja jest
  ograniczona do `prefers-reduced-motion: no-preference`. `lang="pl"`.
- CI: job `ui` dziedziczy `permissions: contents: read`, ma `node-version-file`, `cache: npm` z
  `cache-dependency-path`, `working-directory: ui` i `timeout-minutes: 10`. Lock (v3) zawiera
  opcjonalne binaria dla Linuksa (`@biomejs/cli-linux-x64`, `@rolldown/binding-linux-x64-gnu`,
  `lightningcss-linux-x64-gnu`, `@typescript/typescript-linux-x64`), więc `npm ci` na
  `ubuntu-latest` powinno zadziałać. Akcje są przypięte do tagu `@v4`, a nie do SHA, tak samo jak
  w istniejących jobach.

## Pokrycie planu

| Pozycja | Stan |
|---|---|
| P-1 scaffold, wersje dokładne, `.npmrc save-exact`, `.nvmrc` | ✔ (`engines`, zob. R-11) |
| P-2/P-3 U-1, U-2, U-3, U-5, U-6, U-6b, U-10, U-11, U-13 | ✔ testy zachowania, obserwowalne asercje |
| U-4 (blokada, spacje, `maxLength`) | ✔, brak asercji fokusu (R-01) |
| U-7 (koniec, „Nowa rozmowa”, fokus) | częściowo: brak powrotu fokusu do pola (R-01) |
| U-8 (XSS w 5 miejscach) | częściowo: wektor `filler` słabo sprawdzony (R-07) |
| U-9 / F-01 (parser) | częściowo (R-02, R-05) |
| U-12 (404/409) | tylko 404 (R-08) |
| F-02, F-03, F-11, F-13 | ✔ |
| F-04 | częściowo (R-01, R-04) |
| F-05 `.gitignore` | ✔ (`git check-ignore`: `ui/node_modules` i `ui/dist` ignorowane, `ui/src/App.tsx` nie) |
| F-06 E2E ręczne i fixture'y nagrane | ✔ (procedura nagrania nieodtwarzalna, R-12a) |
| F-07 reguła Biome | ✔ |
| F-08 CI | ✔ (poza `engines`, R-11) |
| F-09, F-10 | ✔ (`npm audit signatures` w CI) |
| F-12 dokumentacja | ✔ Sentry i same-origin; ✘ kanban roadmapy (R-03); Graft rebuild przed archiwum: do zrobienia w P-7 |
| P-7 commit, push, CI, roadmapa | otwarte |

## Dowody testów (uruchomione przez recenzenta, macOS arm64, Node 22.23.2)

| Kontrola | Wynik |
|---|---|
| `npx biome ci .` | czysto (14 plików) |
| `npm run typecheck` (TS 7.0.2) | czysto |
| `npm test` | 17 passed, 3 kolejne przebiegi stabilne, brak ostrzeżeń `act`/key w wyjściu |
| `npm run build` | OK (JS 225,04 kB / 70,88 kB gzip, CSS 2,82 kB) |
| `uv run pytest` | 40 passed, 23 subtesty |
| Ręcznie: bot-core + `npm run dev`, `curl` przez proxy | `GET /` → `lang="pl"`; `POST /v1/conversations` → powitanie; tura → `text/event-stream; charset=utf-8`, `x-accel-buffering: no`, `sentence`×2 + `final` z cytatem; zła rozmowa → 404; po pożegnaniu → `final.end_conversation: true`, kolejna tura → 409; bot-core wyłączony → proxy zwraca **502 text/plain** (UI pokazuje alert startowy, U-11) |
| Sondy parsera (skrypt na `ui/src/sse.ts`, `node --experimental-strip-types`) | `data:` bez spacji ✔; blok bez końcowej pustej linii przy EOF odrzucony ✔ (zgodnie ze specyfikacją); nieznane zdarzenie z danymi, które nie są JSON-em → **wyjątek** (R-02); CRLF rozcięty → **zdarzenie zgubione** (R-05) |

Procesy bot-core i Vite zatrzymałem po sprawdzeniu.
Nie sprawdzałem w prawdziwej przeglądarce ani z czytnikiem ekranu (360 px, reduced-motion, Tab, motywy),
więc pozostaje to ręcznym sprawdzeniem właściciela, tak jak zapisano w `evidence.md`. CI na GitHubie
jeszcze się nie uruchomiło.

## Bezpieczeństwo i prywatność

- **Łańcuch dostaw** (sprawdzone niezależnie, zapytania tylko do odczytu w rejestrze npm, pole `time`):
  158 wpisów w `package-lock.json`, **0 wersji opublikowanych 2026-11-15 lub później**. Najnowsza
  wersja to `tldts@7.5.3` z 2026-11-14T21:01Z, czyli przed granicą 14 dni. Wszystkie wpisy pochodzą
  z `https://registry.npmjs.org/` i mają `integrity`. Skrypt instalacyjny ma tylko `fsevents@2.3.3`
  (opcjonalny, darwin).
- XSS: brak `dangerouslySetInnerHTML` i `innerHTML`. Reguła Biome blokuje regresję. Markdown wymaga
  osobnej decyzji i sanitizera (`decisions.md`).
- CI: bez nowych uprawnień ani sekretów. Gitleaks bez zmian.
- Prywatność: treść rozmowy nie jest logowana ani zapisywana w przeglądarce. Komunikaty błędów nie
  pokazują odpowiedzi serwera. Sentry dla UI jest jawną luką (SH-09), zgodnie z AGENTS.md.
- Plików `.env*` nie czytałem.

## Zgodność z konwencjami

Zmiana jest najmniejsza spójna: bez frameworka CSS, bez biblioteki SSE i bez CORS. Tokeny są
w `:root` z motywem jasnym i ciemnym. Komunikaty są po polsku. Testy przez granicę `fetch` korzystają
z fixture'ów nagranych z bot-core. Diagramów Archify nie zmieniano, bo UI już jest na diagramach
(F-12).

## Dyspozycje

R-01…R-12 mają rekordy w `reviews/review-decisions.md` (sekcja „Implementation review”).
Recenzent proponuje dla nich `Fix now`. `Skip` wymaga zgody właściciela. Pochodna tablica
`reviews/review-decisions-kanban.html` nie istnieje. Według skilla `review-decisions` autor powinien
ją wygenerować po aktualizacji rekordu (recenzent nie edytuje innych plików).
Po poprawkach trzeba powtórzyć kontrole i sprawdzić zmieniony diff.
