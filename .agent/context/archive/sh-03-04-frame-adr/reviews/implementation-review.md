# Implementation review — sh-03-04-frame-adr (SH-03 + SH-04)

- **Data:** 2026-11-29
- **Recenzent:** świeży subagent (niezależny od autora; nie edytował plików projektu poza `reviews/`)
- **Zakres:** dokumentacja bez commitu, baza `HEAD` = `3191aff` (ten sam commit co `rebuild/bank-voicebot` i `main`).
  Przejrzane pliki: `frame.md`, `research.md`, `decisions.md`, `plan.md`, `progress.md`,
  `docs/adr/0001-granice-kontrakty-latencja.md`, diff `docs/vision.md`, diff `docs/roadmap.md`,
  `docs/roadmap-kanban.html` (pochodny). Kontekst tylko do odczytu: `docs/actions.md`, `docs/architecture/track-a.*`,
  `~/dev/Ragger/docs/{vision,roadmap,open-questions}.md`.
- **Poza zakresem:** `docs/intents.md`, `datasets/`, repo Raggera oraz równoległa praca widoczna w drzewie roboczym
  w trakcie review (staged przeniesienie `simplybot/` → `legacy/`, `services/`, `pyproject.toml`, `uv.lock`,
  zmiany w `scripts/*.py`). Te zmiany nie są oceniane.
- **Graft:** serwer MCP Graft nie połączył się (`CONNECTION_CLOSED`); orientacja przez `rg` i bezpośredni odczyt.
- **W trakcie review** ADR zmienił się na dysku (blok `python` → `text`, l. 71); przejrzana wersja bieżąca.

## Wynik

**Revise.** Jedna usterka high (egzekwowanie potwierdzenia w `prepare/commit` nie jest domknięte po stronie
bot-core) i kilka medium (uwierzytelnienie wejścia, prywatność obserwowalności, niejednoznaczna reguła wołania
Raggera, dryf `docs/actions.md` i roadmapy, praca na `main`). Wszystkie poprawki to edycje dokumentów; żadna nie
wymaga nowej decyzji produktowej poza wskazanymi miejscami, gdzie potrzebne jest rozstrzygnięcie właściciela.

## Ustalenia

### High

#### F-01 — Potwierdzenie egzekwowane tylko „obecnością `confirmation_id`”, nie wypowiedzianym „tak”
- **Miejsce:** `docs/adr/0001-granice-kontrakty-latencja.md:106-114`, `:58-60`; `docs/vision.md:176` (D-80)
- **Wpływ:** mock-bank wie jedynie, że wcześniej był `prepare`. Jeśli `commit` (lub `confirmation_id`) jest
  dostępny dla LLM jako narzędzie, model może wykonać `prepare` i `commit` w tej samej turze — dokładnie scenariusz,
  który ADR odrzuca dla flagi `confirmed=true` (l. 163-164). ADR nie mówi też, że „tak” po przerwanym (barge-in)
  zdaniu z podsumowaniem nie może zatwierdzić akcji, ani że wiedza z Raggera (niezaufany tekst) nie może trafić do
  tury, w której LLM ma dostęp do narzędzi. To blokuje CORE-06 i MB-01 (kto i kiedy woła `commit`).
- **Poprawka:** dopisać w §4 (i skrócić w D-80) regułę: `commit` **nie** jest narzędziem LLM; woła go wyłącznie
  maszyna stanów bot-core (CORE-06) w **kolejnej** turze użytkownika, gdy (a) zdanie `summary` zostało w całości
  wyświetlone/wypowiedziane (brak go w zapisie `/interrupt`), (b) odpowiedź sklasyfikowano jako potwierdzenie,
  (c) parametry się nie zmieniły. `confirmation_id` trzymany w stanie rozmowy w bot-core, nigdy w prompcie.
  Narzędzia udostępniane LLM tylko w trasie `action`; fragmenty Raggera traktowane jako dane. Dodać to jako
  scenariusz nadużycia dla SH-07 (injection: „potwierdzam za klienta”).

### Medium

#### F-02 — Niepewny wynik `commit` po timeoucie i akcje wieloobiektowe
- **Miejsce:** ADR `:144`, `:111-113`; `docs/actions.md` A-26 (blokada wszystkich kart + `lock_access`)
- **Wpływ:** timeout 2 s na `commit` → „problem techniczny”, choć akcja mogła się wykonać; użytkownik powtarza
  prośbę, powstaje nowy `prepare` i np. podwójne zamówienie karty. Zdanie „jednorazowy” + „ponowny `commit` zwraca
  ten sam wynik” jest niejednoznaczne (czy replay działa po 5 min?). Brak zasady dla jednego potwierdzenia wielu
  zmian (A-26, A-27 to P0).
- **Poprawka:** w §4/§5: po timeoucie `commit` bot-core ponawia **ten sam** `commit` (bezpieczny dzięki
  idempotencji) albo pyta o status `confirmation_id` przed komunikatem; nigdy nie mówi „nie udało się”, gdy wynik
  nieznany. Doprecyzować: wykonanie jednokrotne, replay zwraca zapisany wynik także po wygaśnięciu. Dodać
  `prepare` dla listy operacji (jedno `summary`, jeden `confirmation_id`, atomowo) albo jawnie: jedna operacja = jedno
  potwierdzenie.

#### F-03 — `summary` generowane przez mock-bank łamie granicę „mock-bank nie zna dialogu”
- **Miejsce:** ADR `:107-109` vs `:43`; `docs/vision.md:173` (D-77)
- **Wpływ:** tekst dla rozmówcy (z formą „pan” — błędna dla części person, por. „Pani” w `docs/actions.md`) powstaje
  w mock-banku; to logika dialogu poza bot-core i rozjazd z profilem/promptem (D-60) i formą do odczytu.
- **Poprawka:** `prepare` zwraca **strukturalne** podsumowanie (operacja, zamaskowany obiekt, parametry związane z
  `confirmation_id`); bot-core renderuje zdanie deterministycznie z szablonu (nie przez LLM), żeby to, co słyszy
  użytkownik, odpowiadało dokładnie temu, co jest związane z `confirmation_id`.

#### F-04 — Brak uwierzytelnienia i własności rozmowy na wejściu do bot-core
- **Miejsce:** ADR `:31-34`, `:44-52`; brak D-53/D-61 w „Opiera się na” (`:6-8`)
- **Wpływ:** D-61 przewiduje konta SimplyBota, ale kontrakt tury nie mówi, kto może tworzyć rozmowy i dopisywać
  tury. Każdy znający `conversation_id` mógłby wysłać „tak” do cudzej rozmowy (zatwierdzając akcję z F-01) lub czytać
  SSE. Granica voice gateway → bot-core też nie ma uwierzytelnienia.
- **Poprawka:** dopisać: rozmowa należy do zalogowanego konta (sesja z CORE-14), każde `turns`/`interrupt`
  sprawdza właściciela; voice gateway uwierzytelnia się tokenem serwisowym i przekazuje id sesji użytkownika;
  `persona_id` wybierany tylko przy tworzeniu rozmowy (D-28), niezmienny. Dodać D-61 do źródeł.

#### F-05 — Granica prywatności dla Langfuse, Sentry, transkryptów i nagrań nieokreślona
- **Miejsce:** ADR `:28`, tabela `:31-38`, `:97`; `docs/vision.md:86` vs D-65/D-69/D-72
- **Wpływ:** ADR redaguje PII tylko w zapytaniu do Raggera. Nie mówi, co trafia do Langfuse bot-core, do Sentry
  (polityka AGENTS.md: bez treści użytkownika i ciał żądań) ani gdzie i w jakiej postaci zapisywane są transkrypty
  i nagrania bez retencji (VA-08, CORE-12; trwały stan poza dyskiem efemerycznym). Rozmówca może sam podyktować
  pełny numer karty lub PIN — S-3 tego nie obejmuje. NFR „transkrypty i logi z redakcją PII” stoi obok decyzji
  o pełnych nagraniach bez retencji.
- **Poprawka:** dodać wiersze tabeli §1: bot-core → Langfuse (transkrypt po redakcji, wyniki narzędzi
  zamaskowane), bot-core → Sentry (tylko metadane techniczne, kody błędów, bez treści tury/zapytania), magazyn
  rozmów (właściciel: bot-core; nagrania surowe vs transkrypt redagowany — wskazać jako otwarte dla właściciela,
  jeśli nie wynika z D-65/D-72). Dodać kryterium/abuse case: podyktowany numer karty jest redagowany w logach.

#### F-06 — Reguła „kiedy Ragger” niejednoznaczna; D-04 nadal „Przyjęta” i sprzeczna z D-44/D-58
- **Miejsce:** `docs/vision.md:100` (D-04), `:140`, `:154`; ADR `:56`, `:65-66`
- **Wpływ:** D-04 („Raggera tylko przy intencjach wiedzowych”) przeczy D-44/D-58 („przy każdej poza akcjami”), a
  ADR wprowadza trasy `meta` i `escalation` bez wskazania, czy wołają Raggera (np. „powtórz”, fraud → natychmiastowa
  eskalacja). CORE-05 i metryka EVAL-03 „zbędne wywołania Raggera” zależą od tej reguły.
- **Poprawka:** w ADR §3 tabela trasa → Ragger tak/nie. Jeśli właściciel nie rozstrzygał `meta`/`escalation`,
  zapisać dosłownie D-58 (tak dla `meta`) i oznaczyć jako pytanie do właściciela. W vision oznaczyć D-04 jako
  „Zmieniona przez D-44/D-58” (analogicznie do D-03) lub dopisać uwagę.

#### F-07 — `docs/actions.md` sprzeczny z ADR §4 / D-80
- **Miejsce:** `docs/actions.md` sekcja „Wykonanie akcji” (`block_card(card_id="c_4321")`, sprawdzenie potwierdzenia
  tylko w bot-core, jednofazowo); `audit_log.customer_id` vs `persona_id` w ADR `:115`, `:129`
- **Wpływ:** MB-01 ma budować „schemat z `docs/actions.md`” — dwa dokumenty opisują inny przepływ i identyfikator
  zawierający końcówkę numeru karty (przeczy „nieprzezroczystym `card_ref`”). AGENTS.md: nie zostawiać znanego dryfu.
- **Poprawka:** zaktualizować szkic przepływu w `docs/actions.md` na `prepare/commit` z `card_ref` i odnośnikiem do
  ADR 0001 §4; ujednolicić nazwę (`customer_id` w bazie, `persona_id` w nagłówku — opisać mapowanie). Plik nie jest
  na liście wykluczeń.

#### F-08 — Rozbieżność harmonogramu z Raggerem rozpoznana, ale nieuzgodniona w roadmapie
- **Miejsce:** `docs/roadmap.md:32` (M2 ← Ragger R-M3), `:95-96` (RAG-02 MVP vs RAG-03 P1); `research.md:23`, `:41`
- **Wpływ:** RAG-02 (MVP) wymaga klucza API i grupy, które w Raggerze są w P1 (Ragger D-19: klucze, grupy i ACL w UI,
  integracja SimplyBot; AUTH-06, R-M5). RAG-02 i RAG-03 opisują ten sam klucz. M2 zależy od R-M3, a realna integracja
  od R-M5 — MVP M2 z prawdziwym Raggerem jest zablokowane.
- **Poprawka:** usunąć duplikat (RAG-02 = tylko grupa / lub scalić z RAG-03), zapisać w uwagach, że MVP M2 działa na
  `FakeKnowledgeClient` albo zależność M2 → Ragger R-M5/AUTH-06; zaznaczyć jako otwarte dla właściciela.

#### F-09 — Praca na `main`, nie na `rebuild/bank-voicebot`
- **Miejsce:** `git branch` → `* main`; D-01 (`docs/vision.md:97`); `plan.md:15` (P-8 commit)
- **Wpływ:** P-8 utworzy commit na gałęzi domyślnej (AGENTS.md: najpierw gałąź). W drzewie są też staged zmiany
  innej pracy (MIG-01), które łatwo dołączyć do commitu dokumentacyjnego.
- **Poprawka:** przed P-8 przełączyć się na `rebuild/bank-voicebot` (ten sam commit bazowy) i commitować tylko pliki
  z zakresu (`git add` po ścieżkach), osobno od MIG-01.

### Low

#### F-10 — ADR §6 po cichu zmienia D-18; porty jako nieoznaczone propozycje
- **Miejsce:** ADR `:152-158`; `docs/vision.md:114` (D-18: `voice/native`); `decisions.md:14-15`
- **Wpływ:** sekcja nazwana „potwierdzenie D-18” zastępuje `voice/native` przez `voice/gateway` — to zmiana przyjętej
  decyzji. Porty 8000/8001/8002/5173 nie są na liście propozycji w `decisions.md`.
- **Poprawka:** nazwać to doprecyzowaniem D-18 (np. w D-77 lub osobnym wierszu) i dopisać porty do listy propozycji.

#### F-11 — Pozostałe nieaktualne stwierdzenia
- **Miejsce i poprawka:**
  - `docs/roadmap.md:12-13` „zbudowany dwa razy równolegle” — sprzeczne z D-43; zmienić na „najpierw A, potem B”.
  - `docs/vision.md:72-73` „`search_knowledge` w Raggerze z filtrami” — po ADR to `KnowledgeClient.search` w grupie
    „simplybot” (filtry → `groups`).
  - `docs/vision.md:98` D-02 wymienia `/answer` — dopisać „zawężone przez D-39”.
  - `docs/vision.md:101` D-05 „po weryfikacji” — przy D-15 brak weryfikacji; dopisać uwagę.
  - `docs/roadmap.md:53` SH-10, `:73` CORE-02, `:87` MB-01 nie odzwierciedlają konsekwencji ADR (`:175-180`):
    `RAGGER_BASE_URL`, `MOCK_BANK_URL`, `MOCK_BANK_TOKEN`, timeouty; `search_query`; `prepare/commit`.
  - `docs/roadmap.md:79` CORE-08 „IBAN do odczytu” vs D-71 „zawsze zamaskowane” — odesłać do otwartego punktu A-14
    w ADR `:188-189`.

#### F-12 — Kryteria sukcesu: luki i obserwowalność
- **Miejsce:** `frame.md:44-51`, `:22`
- **Wpływ:** S-1 „przechodzą w CORE-11 i VA” — VA nie jest narzędziem testowym, brak definicji „przechodzi” (task
  success z EVAL-03?). S-2 bez progu jest raportem, nie kryterium zaliczenia (OK, ale nazwać to). Źródło S-2 to raczej
  D-26/D-32/D-47 + CORE-04 niż D-42 (scenariusze A vs B). Brak kryteriów dla decyzji MVP: barge-in (D-36), logowanie
  (D-61), nagrania/odtwarzanie (D-65/D-72), osobne rozmowy per kanał (D-73), profile (D-60). `frame.md:22` cytuje
  D-46/D-59 dla nagrań (właściwe: D-65/D-72).
- **Poprawka:** S-1: „scenariusze EVAL-01 przez symulator tekstowy (CORE-11) i głosowy (EVAL-02) z task success =
  100% dla P0” albo jawnie „wartość po baseline”; S-2: „raport istnieje, próg po baseline”; dodać S-9 barge-in
  (D-36) i S-10 zapis i odtworzenie rozmowy z oznaczeniem kanału (D-65, D-72, D-73) lub wyjaśnić ich pominięcie.

#### F-13 — Semantyka timeoutów
- **Miejsce:** ADR `:138-150`
- **Wpływ:** nie wiadomo, od kiedy liczony jest `generate` 4 s (od startu generowania czy tury); suma etapów może
  dać ~9 s z jedną frazą wypełniającą; timeout klasyfikacji → `unclear` może liczyć się do „2× niezrozumienie →
  eskalacja” (CORE-09) i eskalować z powodu infrastruktury.
- **Poprawka:** podać punkt odniesienia każdego timeoutu, ewentualnie powtarzanie frazy wypełniającej, i zasadę, że
  `unclear` z timeoutu nie liczy się do limitu niezrozumień.

#### F-14 — Drobne nieścisłości w `research.md` względem Raggera
- **Miejsce:** `research.md:27`, ADR `:165`
- **Wpływ:** wariant „pole `history`” to rekomendowana opcja 1 w Ragger **Q-26**, nie Q-40 (Q-40 / D-86 / D-92 to
  „ostatnie 5 tur”); Ragger API-09 (`history` w `/search`) jest w MVP Raggera. Pominięto, że w Ragger D-19 także grupy
  i ACL w UI są w P1 (wpływa na RAG-02). Pozostałe twierdzenia (D-12, D-13, D-19, D-72, D-75, D-77, D-80, D-84, D-86,
  D-91, D-93, API-01, AUTH-06) zgadzają się z dokumentami Raggera.
- **Poprawka:** poprawić odwołanie na Q-26 (opcja 1) + API-09; dopisać grupy/ACL P1 do wniosku 5.

#### F-15 — Dryf diagramu Archify odłożony bez zadania
- **Miejsce:** `plan.md:32-33`; `docs/architecture/track-a.architecture.json:99` („Drex Max lub Jev (Q-15)”)
- **Wpływ:** ADR zmienia przepływ danych (prepare/commit, SSE tury, redakcja przed Raggerem); AGENTS.md wymaga
  aktualizacji diagramu Archify przy zmienionej architekturze. Odłożenie jest zapisane tylko w planie zmiany.
- **Poprawka:** dodać zadanie w roadmapie (np. przy SH-08 lub nowe) albo zaktualizować `track-a` w tej zmianie i
  poprosić właściciela o przegląd.

### Informacyjne (bez rekordu decyzji)
- Tablica `docs/roadmap-kanban.html` jest zgodna: `python3 scripts/render_roadmap_kanban.py` dał plik identyczny
  bajtowo z kopią roboczą (`cmp` → identyczne); D-03 renderuje się jako „zastąpiona”, licznik decyzji 81.
- Statusy spójne: SH-03/SH-04 „In progress” w roadmapie odpowiadają P-1…P-4 Done, P-5 In progress, P-7 (akceptacja)
  Planned. Po zamknięciu P-5 zaktualizować `progress.md`.
- D-77…D-81 to decyzje techniczne kontraktu, czego wymaga SH-04; poprawnie oznaczone „Do potwierdzenia”, ADR
  „Zaproponowana”. Liczby (timeouty, 5 min, 700 ms) oznaczone jako propozycje.
- Weryfikacja planu `rg -n "OTP|Native|< 1 s|custom LLM|DTMF" docs/vision.md`: pozostały tylko D-03 (oznaczona
  jako zastąpiona) i zdanie „bez telefonii i DTMF” — zgodnie z intencją.
- Brak sprzeczności z D-05, D-15, D-28, D-35, D-39, D-47, D-62, D-63, D-64, D-71, D-73, D-75 poza opisanymi wyżej
  (D-04 w F-06, D-18 w F-10, D-61 w F-04, D-71/IBAN w F-11).

## Pokrycie planu

| Krok | Stan wg review |
|---|---|
| P-1 frame | Wykonany; luki w kryteriach — F-12 |
| P-2 research | Wykonany; drobne nieścisłości — F-14 |
| P-3 ADR | Wykonany; F-01…F-06, F-10, F-13 |
| P-4 vision | Wykonany częściowo: szkic, NFR, tabela, przepływ karty poprawione; pozostały D-04, D-02, D-05, l. 72 — F-06, F-11 |
| P-5 roadmap + tablica | Statusy i RAG-01/RAG-02 zmienione, tablica zgodna; nieuzgodnione RAG-02/03, SH-10, CORE-02, MB-01, l. 13 — F-08, F-11 |
| P-6 review | Ten dokument |
| P-7, P-8 | Nierozpoczęte; uwaga dla P-8 — F-09 |

Weryfikacje z planu: spójność `rg` — wykonana (OK); „każda decyzja ma źródło lub jest propozycją” — częściowo
(F-10); render tablicy — wykonany (identyczny). Testów automatycznych brak (zmiana dokumentacyjna) — zgodnie z planem.
`docs/testing-strategy.md` nie istnieje (SH-07), więc mapa ryzyk planu jest wstępna; F-01, F-04 i F-05 należy
przenieść jako scenariusze nadużyć do SH-07.

## Bezpieczeństwo i prywatność

Projekt kontraktu idzie w dobrą stronę (nieprzezroczyste referencje, maskowanie w głąb, podwójne sprawdzenie
właściciela, audyt odmów, token serwisowy, redakcja przed Raggerem), ale przed MB-01/CORE-06/VA-02 trzeba domknąć:
kto woła `commit` i na podstawie czego (F-01), co z niepewnym wynikiem (F-02), uwierzytelnienie wejścia (F-04) oraz
dane w Langfuse/Sentry/magazynie rozmów (F-05). Żadne sekrety ani dane osobowe nie pojawiają się w przeglądanych plikach.

## Zgodność z konwencjami

Polski, rejestr decyzji w `vision.md` jako kanoniczny, tablica pochodna wygenerowana skryptem, kontekst zmiany w
`.agent/context/changes/<id>/` — zgodnie z AGENTS.md. Odstępstwa: F-09 (gałąź), F-15 (Archify), F-07 (dryf dokumentu).

---

# Runda 2 — ponowna recenzja poprawek (2026-11-29)

- **Recenzent:** ten sam świeży subagent co w rundzie 1 (niezależny od autora; bez edycji poza `reviews/`).
- **Baza i gałąź:** `rebuild/bank-voicebot` @ `3191aff`; zmiany nadal bez commitu.
- **Zakres:** ADR 0001 (wersja po rewizji), diff `docs/vision.md`, `docs/roadmap.md`, `docs/actions.md`,
  `frame.md`, `research.md`, `decisions.md`, `plan.md`, `progress.md`, `reviews/review-decisions.md`.
  Zmiany MIG-01 (pyproject, `services/`, `legacy/`, `uv.lock`, `scripts/`, README, pozostałe docs) — nie oceniane.
- **Sprawdzenia:** `python3 scripts/render_roadmap_kanban.py` → wynik bajtowo identyczny z kopią roboczą
  (tablica aktualna: 84 decyzje, SH-11 obecne, D-04 jako „doprecyzowana”). `rg` po identyfikatorach zakresów
  (`S-1…S-8`, `D-76…D-81`, `D-77…D-81`) — wyniki niżej w N-1.

## Weryfikacja ustaleń z rundy 1

| REV | Stan | Dowód |
|---|---|---|
| REV-001 | Rozwiązane | ADR `:124-140` (LLM: tylko odczyty i `prepare`, tylko w trasie `action`; `commit` wyłącznie z CORE-06 w kolejnej turze, pytanie wypowiedziane w całości, zmiana tematu anuluje), `:40` (`confirmation_id` poza promptem); D-80; `docs/actions.md` przepływ; SH-07 przejmuje abuse case |
| REV-002 | Rozwiązane | ADR `:141-151` (konsumpcja przy pierwszym `commit`, replay po 5 min, `GET /v1/confirmations/{id}`, brak samodzielnego ponowienia, narzędzie złożone atomowo), `:184-185` |
| REV-003 | Rozwiązane | ADR `:39`, `:49-50`, `:130-135` (strukturalny `effect`, zdanie z szablonu w bot-core) |
| REV-004 | Rozwiązane (z uwagą N-4) | ADR `:62-66`, `:36-37`; D-83; S-10 |
| REV-005 | Rozwiązane | ADR `:42-44`, `:54-58` (Sentry: allowlista metadanych; nagrania niezredagowane świadomie, OPS-02); D-83; S-11 |
| REV-006 | Czeka na właściciela | ADR `:85-86` oznaczone **[propozycja]**; D-84 „Do potwierdzenia”; D-04 ze statusem „Doprecyzowana” (uwaga N-2) |
| REV-007 | Rozwiązane (z uwagą N-3) | `docs/actions.md` przepływ `prepare/commit`, `card_ref` bez fragmentów numerów, `confirmations`, `audit_log.faza`, mapowanie `X-Persona-Id` = `customers.id` |
| REV-008 | Czeka na właściciela | `docs/roadmap.md` RAG-02/RAG-03: rozbieżność i duplikat jawnie opisane jako decyzja właściciela |
| REV-009 | Rozwiązane | `git branch --show-current` → `rebuild/bank-voicebot`; `progress.md` P-8: commit po ścieżkach |
| REV-010 | Rozwiązane | ADR `:9-11`, `:193-200`; D-82 |
| REV-011 | Rozwiązane | roadmap l. 13, SH-10, CORE-02, CORE-06, CORE-08, MB-01; vision l. 72, D-02, D-05 (link na zamaskowany kontakt — zgodne z A-19 w `docs/actions.md`) |
| REV-012 | Rozwiązane (z uwagą N-1) | `frame.md` S-1 (definicja „przechodzi”), S-2 (źródła D-11/D-32/D-47), S-9…S-11 |
| REV-013 | Rozwiązane | ADR `:173-176`, `:181`, `:186-187` |
| REV-014 | Rozwiązane | `research.md` (Q-26 wariant 1, API-09, grupy/ACL w P1); ADR `:211` |
| REV-015 | Rozwiązane (z uwagą N-1) | roadmap SH-11 |

Sprawdzenie krzyżowe `docs/actions.md` ↔ ADR §4 ↔ D-80/D-83/D-84: przepływ, kto woła `commit`, nieprzezroczyste
referencje, audyt (`prepare`/`commit`/odczyt), tabela `confirmations` i `GET /v1/confirmations/{id}` są spójne.
D-83 jest zgodna z D-61, D-65 i D-72; D-84 nie przeczy przyjętym decyzjom (doprecyzowuje D-58, który nie
rozstrzygał `meta`/`escalation`) i jest poprawnie oznaczona jako propozycja. Nie znalazłem nowych sprzeczności z
D-05, D-15, D-28, D-35, D-39, D-47, D-62, D-63, D-64, D-71, D-73, D-75.

## Nowe ustalenia rundy 2

### Medium

#### N-1 — Rekordy kanoniczne nie nadążają za poprawkami (zakres decyzji i kryteriów)
- **Miejsce:** `docs/vision.md:172` (D-76 „S-1…S-8”), `decisions.md:7` (S-1…S-8; brak D-82…D-84),
  `plan.md:8`, `:11`, `:14` (S-1…S-8, D-76…D-81; P-7 akceptuje tylko D-76…D-81), `plan.md:32-33` (diagram „poza
  zakresem”, choć jest SH-11), `plan.md` bez kroku dla `docs/actions.md`, `progress.md:8` (D-76…D-81),
  `docs/roadmap.md:48` (SH-04: „D-77…D-81 czekają na akceptację”).
- **Wpływ:** frame ma teraz S-1…S-11 (S-10 dostęp, S-11 transkrypt i nagranie), a rejestr i plan akceptacji nadal
  mówią o S-1…S-8 i D-76…D-81. Akceptacja w P-7 według planu zostawiłaby D-82…D-84 jako „Do potwierdzenia”, a
  właściciel zatwierdzałby D-76 bez S-9…S-11. To niezgodność plan/progress ↔ dokumenty, którą
  `implementation-review` traktuje jako revise.
- **Poprawka:** D-76 → „S-1…S-11” (dopisać barge-in, dostęp, zapis rozmów); `decisions.md` → wiersze D-82…D-84
  i S-1…S-11; `plan.md` → P-1 S-1…S-11, P-4/P-7 D-76…D-84, krok dla `docs/actions.md`, usunąć zdanie o diagramie
  poza zakresem (odesłać do SH-11); `progress.md` P-4 → D-76…D-84 i notka o `actions.md`; roadmap SH-04 →
  „D-77…D-84”. Potem ponownie wyrenderować tablicę.

### Low

#### N-2 — D-04 wskazuje złą decyzję doprecyzowującą; legenda statusów nieaktualna
- **Miejsce:** `docs/vision.md:100` („Doprecyzowana przez D-58 i D-79”), `:92-93` (legenda statusów)
- **Wpływ:** reguła tras jest w D-84, a D-79 dotyczy klienta `KnowledgeClient`. Legenda nie zawiera statusów
  `Zastąpiona…`, `Doprecyzowana…` ani wariantu `Przyjęta (…)`, które rejestr już stosuje.
- **Poprawka:** „Doprecyzowana przez D-58 i D-84 (propozycja)”; uzupełnić legendę statusów.

#### N-3 — Tabela akcji A-26/A-27 nie odzwierciedla narzędzia złożonego; forma grzecznościowa bez źródła
- **Miejsce:** `docs/actions.md` wiersze A-26, A-27 (`block_card(temporary)` (wszystkie), `lock_access`) vs ADR
  `:149-151` i punkt „Akcje złożone” w `docs/actions.md`; ADR `:133-134` „Potwierdza pan?” vs `docs/actions.md`
  „Potwierdza Pani?”, schemat `customers` bez pola, z którego szablon wziąłby formę.
- **Wpływ:** MB-01 może zbudować osobne narzędzia z osobnymi potwierdzeniami (sprzecznie z „jedno tak = cały
  zakres”); szablon potwierdzenia nie ma danych do formy grzecznościowej.
- **Poprawka:** w kolumnie „Narzędzia” A-26/A-27 wpisać narzędzie złożone (np. `protective_lock`); w ADR/szablonie
  przyjąć formę neutralną („Czy potwierdzasz…?”/„Potwierdzić?”) albo dodać pole formy do `customers` w seed.

#### N-4 — Uwierzytelnienie „zawsze” vs „poza localhost”; właściciel magazynu rozmów
- **Miejsce:** ADR `:62` („każde wywołanie wymaga sesji”) vs `:225` („CORE-14 warunkiem udostępnienia poza
  localhost”); ADR `:44` „magazyn rozmów (bot-core / gateway)”; ADR `:239` „CORE-08 … (P1)” (CORE-08 jest MVP;
  P1 jest tylko A-14).
- **Wpływ:** niejasne, czy lokalnie (przed CORE-14) kontrakt tury działa bez sesji, co rozmywa S-10; dwa serwisy
  jako właściciel trwałego magazynu utrudniają VA-08/CORE-12.
- **Poprawka:** zapisać jawnie: przed CORE-14 tryb deweloperski tylko na localhost z jednym kontem technicznym,
  po CORE-14 sesja zawsze wymagana; wskazać jednego właściciela zapisu (np. bot-core zapisuje transkrypt i
  przyjmuje nagranie od gateway). Poprawić „CORE-08 (P1)” na „A-14 (P1); CORE-08 w MVP czyta IBAN zamaskowany”.

## Wynik rundy 2

**Revise (drobne poprawki dokumentów).** Wszystkie ustalenia z rundy 1 poza REV-006 i REV-008 są rozwiązane i
poparte dowodem; poprawki nie wprowadziły sprzeczności w kontrakcie bezpieczeństwa. Pozostaje N-1 (niespójność
rekordów kanonicznych z zakresem akceptacji) oraz drobne N-2…N-4. Po ich poprawie i ponownym renderze tablicy
zmiana kwalifikuje się do **approve warunkowego wyłącznie od decyzji właściciela w REV-006 (D-84) i REV-008
(RAG-02/RAG-03)** — bez kolejnej pełnej rundy; wystarczy sprawdzenie `rg` z N-1.
