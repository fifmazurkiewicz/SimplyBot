# Instalacja SimplyBot

Kontekst: [vision](vision.md), granice i kontrakty:
[ADR 0001](adr/0001-granice-kontrakty-latencja.md). Stan na `main` po fazach I/J —
[roadmap](roadmap.md).

## Wymagania

- [uv](https://docs.astral.sh/uv/) 0.12+ (instaluje też Pythona 3.12, jeśli go brak)
- Node.js 22 (wersja w `ui/.nvmrc`) i npm — dla UI
- Git
- Docker nie jest wymagany. Opcjonalnie (SH-06, `docker compose`) — lokalnie
  przez OrbStack: dodaj `~/.orbstack/bin` do `PATH`.

## Docker Compose (SH-06, opcjonalnie)

Wygodny stack bez ręcznego uruchamiania czterech terminali:

| Serwis | Port hosta |
|---|---|
| bot-core | 8080 |
| mock-bank | 8001 |
| voice gateway | 8002 |
| UI (Vite dev) | 5173 |

```bash
docker compose up --build
```

Potem otwórz `http://127.0.0.1:5173`. Proxy UI kieruje `/v1` na bot-core, a
`/v1/voice` (w tym WebSocket) na gateway — jak w `ui/vite.config.ts`.

Domyślne konto admin w obrazie: login `admin`, hasło `admin-admin-admin` (tylko
ten lokalny stack). Wiedza i klasyfikator są offline (`fake` + `stub`); do Raggera
/OpenRoutera nadal używaj uruchomienia przez `uv` (sekcje poniżej).

Opcjonalnie ElevenLabs: ustaw w `docker compose` zmienne `VOICE_GATEWAY_*` (patrz
`.env.example`). `VOICE_GATEWAY_ELEVENLABS_API_KEY` służy do STT/TTS. Volume
`bot-core-data` trzyma SQLite kont między restartami.

Obrazy nie mają hot-reloadu — po zmianie kodu: `docker compose up --build`.

## Instalacja

```bash
git clone <adres-repozytorium> SimplyBot
cd SimplyBot
uv sync            # Python 3.12 + wszystkie serwisy workspace'u + narzędzia dev
uv run mkdocs serve -a 127.0.0.1:8090   # opcjonalnie: dokumentacja (MkDocs, grupa dev)
```

## Uruchomienie serwisów

Lokalnie **bot-core na `:8080`**, żeby nie kolidować z Raggerem na `:8000` i żeby
zgadzało się z proxy Vite (`ui/vite.config.ts` → `http://127.0.0.1:8080`).
Docker Compose też mapuje bot-core na 8080.

```bash
cp .env.example .env   # uzupełnij lokalnie; nie commituj sekretów
uv run --package bot-core uvicorn bot_core.main:create_app --factory --reload --host 127.0.0.1 --port 8080
uv run --package mock-bank uvicorn mock_bank.main:app --reload --host 127.0.0.1 --port 8001
uv run python -m voice_gateway   # opcjonalnie :8002 — docs/voice-gateway.md
```

Sprawdzenie: `curl localhost:8080/health` i `curl localhost:8001/health` →
`{"status": "ok", ...}`.

bot-core zapisuje rozmowy trwale w SQLite
(`BOT_CORE_CONVERSATIONS_DB_PATH`, domyślnie `data/bot-core-conversations.sqlite`),
więc restart i `--reload` zachowują zakładki Rozmowy i Debug. Retencja TTL (OPS-02):
`BOT_CORE_CONVERSATION_RETENTION_DAYS` / `BOT_CORE_RETENTION_RECORDING_DAYS`
(domyślnie 30 / 30; `0` = bez TTL) — [ops-rodo-retention.md](ops-rodo-retention.md).
Uruchamiaj jeden worker bot-core: proces utrzymuje cache obiektów rozmów, a SQLite jest
źródłem trwałości restartu, nie mechanizmem synchronizacji kilku workerów.

## UI (czat w przeglądarce)

```bash
cd ui
npm ci                 # dokładnie wersje z package-lock.json
npm run dev            # http://127.0.0.1:5173 — /v1 → bot-core :8080; /v1/voice → :8002
```

Najpierw uruchom bot-core (wyżej). Admin: **Rozmowy** i **Debug**
(`GET /v1/admin/conversations`, `…/debug`). Nowe zależności dodawaj z karencją 14 dni:
`npm install --save-exact <pakiet>@<wersja> --before=<data sprzed 14 dni>` i sprawdź
wiek wersji w rejestrze (`npm view --before` ignoruje datę — wybieraj wersję po polu `time`).

### Zakładka ElevenLabs (D-169)

Ustaw w `.env` (lub w środowisku terminala UI) `VITE_ELEVENLABS_AGENT_ID=<ID publicznego agenta z panelu
ElevenLabs>` i uruchom `npm run dev` ponownie (zmienna jest wczytywana przy starcie/buildzie). Puste =
zakładka pokazuje komunikat. Klucza API ElevenLabs tu nie wpisuj: widget używa tylko ID agenta.

## Rozmowa z botem (S0)

```bash
uv run --package bot-core bot-core-chat     # czat w terminalu, w procesie
```

Przez HTTP (SSE): przykład `curl` w [api-reference.md](api-reference.md). Domyślnie
wiedza z Raggera (`HttpKnowledgeClient`); offline: `BOT_CORE_KNOWLEDGE_CLIENT=fake`
(D-85).

## Zmienne środowiskowe

```bash
cp .env.example .env   # potem uzupełnij lokalnie; .env jest w .gitignore
```

Twarde sekrety (bez promptów): lista w `.env.required`. Prompty answerera (chat vs
voice) edytujesz w UI **Ustawienia** (admin) — zapis w SQLite kont, nie w `.env`.

| Zmienna | Przyrost | Opis |
|---|---|---|
| `BOT_CORE_ENVIRONMENT` | S0 | `local` / `test` / `production`; `production` wymaga kont (CORE-14) |
| `BOT_CORE_ACCOUNTS_DB_PATH` | S2 | SQLite kont SimplyBota; CLI: `python -m bot_core.accounts create-admin --login …` |
| `BOT_CORE_CONVERSATIONS_DB_PATH` | P1 / D-123 | SQLite rozmów, Debug i nagrań; domyślnie `data/bot-core-conversations.sqlite` |
| `BOT_CORE_CONVERSATION_RETENTION_DAYS` | P1 / D-123 | TTL całej rozmowy wraz z transkryptem i Debug, domyślnie 30; `0` wyłącza TTL |
| `BOT_CORE_SESSION_COOKIE_SECURE` | S2 | `true` w HTTPS; lokalnie `false` |
| `BOT_CORE_SESSION_IDLE_TIMEOUT_MIN_*`, `BOT_CORE_SESSION_ABSOLUTE_TIMEOUT_H_*` | S2 | wygasanie sesji user/admin |
| `BOT_CORE_LOGIN_MAX_ATTEMPTS`, `BOT_CORE_LOGIN_LOCKOUT_MIN`, `BOT_CORE_LOGIN_MAX_ATTEMPTS_IP` | S2 | limit brute-force logowania |
| `ADMIN_LOGIN`, `ADMIN_PASSWORD` (alias `BOT_CORE_ADMIN_*`) | S2 | Bootstrap pierwszego admina przy pustej bazie (#68). **Lokalnie** może być krótkie (np. `admin`/`admin`) — jedyny wyjątek od polityki ≥12. **`production`:** te same zmienne wymagają hasła ≥12 (albo użyj `BOT_CORE_BOOTSTRAP_ADMIN_*` z hashem). `POST /v1/accounts` zawsze egzekwuje ≥12 |
| `BOT_CORE_BOOTSTRAP_ADMIN_LOGIN`, `BOT_CORE_BOOTSTRAP_ADMIN_PASSWORD_HASH` | S2 | **wymagane przy `production` i pustej tabeli kont**: login admina + gotowy hash Argon2 (nie jawne hasło); lokalnie zamiast tego CLI `create-admin` |
| `BOT_CORE_KNOWLEDGE_CLIENT` | S0 / S4 | `http` (domyślnie od F1/#18: prawdziwy Ragger, wymaga `RAGGER_*`) albo `fake` (tylko izolowane testy/offline, D-85) |
| `RAGGER_BASE_URL` | S4 | bazowy URL Raggera; **wymagany przy `http`** (bez niego start jest odrzucany); Ragger z kontraktem ≥ 3.2.0 (`/v1/simplybot/search`, D-146; wcześniej ≥ 3.1.0, D-136) — starszy odrzuca każde wyszukiwanie (404/422) |
| `RAGGER_API_KEY` | S4 | **wymagany przy `http`**; klucz API aplikacji SimplyBot (sekret — tylko w `.env`); grupa „simplybot” (D-62) |
| `RAGGER_UPLOAD_API_KEY` | F1 | opcjonalny klucz Raggera ze scope `write` w grupie `simplybot` do uploadu PDF z panelu admina; pusty → `RAGGER_API_KEY` |
| `BOT_CORE_GROUP_DOCS_DOCX_ENABLED` | F1 | `true` włącza upload DOCX w Dokumentach grupy (domyślnie `false`, do czasu obsługi DOCX w Raggerze) |
| `BOT_CORE_BUDGET_KNOWLEDGE_S` (miękki, D-103), `BOT_CORE_TIMEOUT_KNOWLEDGE_S`, `BOT_CORE_TIMEOUT_FIRST_SENTENCE_S`, `BOT_CORE_FILLER_AFTER_S` | S0 | timeouty w sekundach (ADR 0001 §5); dotyczą **głosu**; filler musi być krótszy od budżetu pierwszego zdania |
| `BOT_CORE_ANSWER_MAX_DOCS` (10, 1–30), `BOT_CORE_ANSWER_MAX_CONTEXT_CHARS` (30000) | D-133 | ile dokumentów z Raggera (i ile znaków łącznie) dostaje model odpowiadający — czat i głos; Ragger jest pytany o co najmniej tyle wyników. Pierwszy dokument zawsze przechodzi, dalsze odpadają po przekroczeniu limitu znaków |
| `BOT_CORE_CHAT_TIMEOUT_KNOWLEDGE_S` (30), `BOT_CORE_CHAT_TIMEOUT_TURN_S` (45) | D-115 | te same limity dla **czatu** (dłuższe); po przekroczeniu bot mówi „Nie udało mi się teraz znaleźć odpowiedzi…”, nie komunikat o awarii |
| `BOT_CORE_TIMEOUT_CLASSIFY_S`, `BOT_CORE_TIMEOUT_TOOL_S` | S1 | timeouty klasyfikacji LLM i narzędzi mock-banku |
| `BOT_CORE_MOCK_BANK_URL` | S1 | adres mock-banku; pusty → `FakeBankClient` (bez sieci); w `.env.example` przykład `http://127.0.0.1:8001` (zakomentowany, bo wymaga tokenu) |
| `BOT_CORE_MOCK_BANK_TOKEN` | S1 | współdzielony sekret bot-core ↔ mock-bank (Bearer); wymagany, gdy URL niepusty; **musi być identyczny z `MOCK_BANK_TOKEN`** |
| `MOCK_BANK_TOKEN` | S1 | ten sam sekret po stronie mock-banku; lokalnie losowy ciąg (`python3 -c "import secrets; print(secrets.token_urlsafe(32))"`), tylko w `.env` |
| `OPENROUTER_API_KEY` | S1 | klucz OpenRouter (sekret — tylko w `.env`) |
| `BOT_CORE_VOICE_ANSWER_MODEL` | S1 | model odpowiedzi wiedzowej w głosie (D-150); pusty = `google/gemini-3.5-flash-lite`, czat zostaje na `google/gemini-3.8-flash` |
| `OPENROUTER_MODEL` | S1 | informacyjnie; kod trzyma stały `google/gemini-3.8-flash` |
| `BOT_CORE_CLASSIFIER_DECISIONS_TIMEOUT_S` | S1 | timeout modelu decyzyjnego (D-132), domyślnie 4 s (2 s ucinało zimny start); po nim pytanie idzie do wiedzy (D-133) |
| `BOT_CORE_CLASSIFIER_BACKEND` | S1 | `openrouter` (domyślnie) / jawny `stub` do smoke offline |
| `BOT_CORE_CLASSIFIER_THRESHOLD` | S1 | minimum pewności [0,1], domyślnie 0.75; niżej dopytanie |
| `BOT_CORE_OPENROUTER_DAILY_SPEND_LIMIT_USD` | S1 | limit wydatków OpenRouter w procesie (domyślnie 5 USD); osobno ustaw limit kredytu w panelu OpenRouter |
| `BOT_CORE_OPENROUTER_PRICE_MARGIN` | S1 | mnożnik ceny listowej → `max_price` i rezerwa (domyślnie 1.2 = +20%) |
| `MOCK_BANK_ENVIRONMENT` | S2 | środowisko mock-banku (`local` domyślnie); bot-core używa `BOT_CORE_ENVIRONMENT` |

CORE-02/08 korzystają z OpenRoutera przez httpx: intencje przez Decisions API,
odpowiedzi i przepisanie pytania z wymuszonym tool calling i lokalną walidacją.
Wypowiedź idzie do modelu dopiero po redakcji PII (ADR §3).
Klucz ustaw lokalnie; brak klucza kończy turę komunikatem technicznym, bez
ukrytego przełączenia na stub. Offline walking skeleton:
`BOT_CORE_CLASSIFIER_BACKEND=stub uv run --package bot-core bot-core-chat`.
Generator i przepisanie pytania używają stałego `google/gemini-3.8-flash`;
`OPENROUTER_MODEL` nie zmienia modelu w kodzie. Zapytanie do Raggera powstaje
z pytania klienta (D-110).

Ścieżka online ma wspólny limit wydatków w procesie
(`BOT_CORE_OPENROUTER_DAILY_SPEND_LIMIT_USD`); po przekroczeniu tura kończy się
komunikatem technicznym. To nie zastępuje limitu kredytu na koncie OpenRouter —
ustaw go w panelu dostawcy jako drugą warstwę (REV-03).

Pomiar: `uv run python datasets/intents/evaluate.py`. Gold v1.1 (160 rekordów),
raporty w `datasets/intents/reports/` (`decisions-v1.1.json`); timeout eval 30 s służy
pomiarowi jakości, nie ocenie budżetu latencji. Brak klucza daje exit 2 i raport bez metryk.
Budżet 0.94 USD, rezerwowany przed każdym żądaniem i rozliczany z `usage.cost`.
Dziennik `decisions-budget.json` i jego `.lock` współdzielą procesy; zmiana ścieżki raportu
nie resetuje dziennika. Nie usuwaj/resetuj dziennika, nie ponawiaj po nieznanym koszcie.
Raporty `core-02-*` to historia pomiaru klasyfikatora sprzed D-132.
Ceny listowe × `BOT_CORE_OPENROUTER_PRICE_MARGIN` (domyślnie +20%) to `max_price` i baza
rezerwy; podwyżka u dostawcy powyżej capu wyłączy model (REV-04).

### Klasyfikator intencji (D-132)

Jedynym klasyfikatorem jest `google/gemini-decision-1` (OpenRouter Decisions API,
ok. 0,3–0,5 s). Niska pewność albo awaria modelu → bot dopytuje; drugiego modelu nie ma.
Wymagane: `OPENROUTER_API_KEY`, limit wydatków procesu i mnożnik cen
`BOT_CORE_OPENROUTER_PRICE_MARGIN`. Zmienna `BOT_CORE_CLASSIFIER_MODEL` została usunięta
(pozostawiona w `.env` jest ignorowana). Backend `stub` nie wywołuje żadnego dostawcy.

### Langfuse (EVAL-04)

Trace'y rozmów (trace na rozmowę, span na turę i etap: klasyfikacja z intencją i pewnością,
router, wiedza, odpowiedź; koszt z `usage.cost` OpenRoutera, wersja promptu) trafiają do
**Langfuse Cloud** tylko po ustawieniu `LANGFUSE_PUBLIC_KEY` i `LANGFUSE_SECRET_KEY` w `.env`
(klucze z projektu w Langfuse Cloud: Settings → API Keys). Domyślny `LANGFUSE_HOST` to
`https://cloud.langfuse.com` (EU). Dla regionu US ustaw
`LANGFUSE_HOST=https://us.cloud.langfuse.com`. Samodzielny hosting wymaga jawnego
ustawienia hosta; `http` jest dozwolone tylko dla localhost/127.0.0.1.
Bez kluczy trace'y są wyłączone, a awaria Langfuse nie wpływa na rozmowę. Treść wypowiedzi
i odpowiedzi jest redagowana (PAN, NRB, PESEL, telefony, e-mail, PIN/hasła, klucze, cyfry
słowami z ASR) przed wysłaniem (D-83); redakcja regexowa nie wykrywa imion i adresów,
więc dane prawdziwe wymagają redakcji modelowej (do decyzji przed danymi prawdziwymi).

#### Scores z symulacji EVAL-02

Po zakończeniu scenariusza symulator zapisuje score `simulation_pass` w trace tej
samej rozmowy (`conversation_id`): `1.0`, gdy `outcome == expected`, inaczej `0.0`.
Oczekiwana eskalacja też oznacza pass. Score mierzy zgodność z oczekiwaniem
scenariusza, nie stan mock-banku (`verified=false`). Nie zawiera transkryptu ani
powodu błędu. Kolejka wysyłki jest opróżniana przed zakończeniem przebiegu;
awaria Langfuse nie zmienia wyniku symulacji.

Przykład bez OpenRouter (stub):

```bash
uv run python -m eval_simulator --scenario SC-03 --stub --name eval-04-scores
```

Aby wysłać trace i score, ustaw lokalnie `LANGFUSE_PUBLIC_KEY` oraz
`LANGFUSE_SECRET_KEY` jako zmienne procesu; `--stub` nie odczytuje `.env`.
`LANGFUSE_HOST` pozostaje opcjonalny (domyślnie Cloud EU). Bez któregokolwiek klucza
trace i score są no-op, bez żądań do Langfuse. Szczegóły i format raportów:
README w repo: `eval/simulator/README.md` (poza katalogiem `docs/`).

Klucze ElevenLabs (S3) dochodzą ze swoim przyrostem. Ragger: sekcja S4 niżej.
Sekretów nie wklejaj do czatu ani do commitów.

## Stary prototyp (historia)

Poprzednia wersja (czat RAG na langchain 0.0.x + Qdrant + Streamlit, upload,
embeddingi, stary SDK ElevenLabs) została usunięta w MIG-03. Kod sprzed
usunięcia: commit `50bea29f861c158396461a9cc3a38905470a8bf3`
(`legacy/simplybot/` w drzewie tego commita).

## S4 — Ragger zamiast fake (Fazy D–E)

Domyślnie bot-core woła **prawdziwego Raggera** (`HttpKnowledgeClient`, `POST /v1/simplybot/search`;
`BOT_CORE_KNOWLEDGE_CLIENT=http` jest domyślne od F1/#18). Wyszukiwanie to hybryda po stronie
Raggera (BGE ‖ BM25); bot-core tylko wysyła zapytanie i cytuje wyniki. `fake`
(`FakeKnowledgeClient`, D-85) to jawny wybór do izolowanych testów.
Lokalne demo end-to-end (seed → env → smoke, bez bench): [demo-ragger.md](demo-ragger.md).

### Uruchomienie z prawdziwym Raggerem

1. W Raggerze: aplikacja SimplyBot z dostępem do grupy **`simplybot`** (D-62)
   oraz klucz API `read` (Faza B / AUTH-06). Klucza nie commituj.
2. W lokalnym `.env` (wzór w `.env.example`):

```bash
BOT_CORE_KNOWLEDGE_CLIENT=http
RAGGER_BASE_URL=https://<host-raggera>   # alias: RAGGER_URL; lokalnie http://127.0.0.1:<port>
RAGGER_API_KEY=<klucz-z-panelu-Raggera>  # tylko .env; puste miejsce w .env.example
```

3. Restart bot-core. Trasa `knowledge` woła Raggera z `scope.group_ids=["simplybot"]`
   (stała `KNOWLEDGE_GROUPS` w bot-core) i nagłówkami `Authorization: Bearer` + `X-API-Key`.
   `fake` włączasz jawnie (`BOT_CORE_KNOWLEDGE_CLIENT=fake`) tylko do testów offline.
   Klasyfikator OpenRouter: `BOT_CORE_TIMEOUT_CLASSIFY_S` ≥ 8 s i
   `BOT_CORE_TIMEOUT_FIRST_SENTENCE_S` ≥ classify (domyślnie 30 s głos; czat: `BOT_CORE_CHAT_TIMEOUT_TURN_S`, 45 s).
   Timeout tury kończy się powodem `technical:timeout:<etap>` (`classify`, `rewrite`, `ragger`, `answer_llm`);
   czasy etapów i limit tury widać w Debug → „Czasy etapów”. Jeśli tury są ucinane wcześniej,
   sprawdź lokalną wartość `BOT_CORE_TIMEOUT_FIRST_SENTENCE_S` w `.env`.
   Poniżej 30 s bot-core ostrzega przy starcie: odpowiadający (`google/gemini-3.8-flash`) sam
   decyduje, ile „myśli”, i w pomiarze z 2026-12-23 (ok. 27 tys. znaków dokumentów, zapytanie
   głosowe) poprawne odpowiedzi trwały 8–37 s. Limit tokenów rozumowania jest przez dostawcę
   ignorowany, więc przy 12 s na całą turę część odpowiedzi kończy się `timeout:answer_llm`.

Bez `RAGGER_BASE_URL` / `RAGGER_API_KEY` start z `http` jest odrzucany.

### Scope `groups` dla grup użytkowników (D-125, kontrakt od 1.6.0)

Tworzenie i usuwanie grup w „Moje grupy” woła `POST /v1/groups` i `DELETE /v1/groups/{id}`
w Raggerze. Ragger odpowiada na to tylko kluczowi ze scope **`groups`**; bez niego zwraca
`403 insufficient_scope`, a UI pokazuje „Brak uprawnień do tej operacji.”. Klucz z `read`
i `write` nie wystarcza. Czytanie i wyszukiwanie dalej wymaga `read`, upload `write`.

Scope nadaje się **przy wystawianiu klucza**, istniejącego klucza nie da się rozszerzyć.
Panel admina Raggera tylko wyświetla klucze i je unieważnia, więc nowy klucz wystaw tak:

- tryb „Analizuj i reindeksuj” (D-153) wymaga dodatkowo scope `analyze_reindex` na kluczu
  `RAGGER_API_KEY` oraz `ANALYZE_REINDEX_ENABLED=true` po stronie Raggera (domyślnie wyłączone);
- CLI Raggera: `uv run ragger-admin key create --app simplybot --group simplybot --scope read --scope write --scope groups`
- albo zalogowany admin: `POST /v1/admin/keys` z `{"app_name": "simplybot", "group_ids": ["simplybot"], "scopes": ["read", "write", "groups"]}`.

Klucz jest pokazany raz. Wpisz go lokalnie do `RAGGER_API_KEY` w `.env` (nie wklejaj go do czatu
ani PR), zrestartuj bot-core, a stary klucz unieważnij w panelu admina Raggera („Unieważnij”).
Jeśli używasz osobnego `RAGGER_UPLOAD_API_KEY`, ma on mieć `write` i dostęp do grup, do których
wgrywasz: grupa utworzona kluczem jest przypięta tylko do niego.

Wersje: pin kontraktu w repo to **2.1.0** (D-128; 2.0.0 usunął pola `drex*`, 2.1.0 dodał `title` i daty dokumentów); scope `groups` obowiązuje od 1.6.0.

Adapter redaguje PII przed wysłaniem, nie ponawia żądań i nie spada na fake
przy błędzie. Produkcja: `https` w `RAGGER_BASE_URL`. Live (owner, skip w CI):
`uv run pytest services/bot-core/tests/test_ragger_live_search.py -q` — wymaga
zaindeksowanego PDF w grupie `simplybot` (stages bm25/knn/rrf).

### Upload PDF/DOCX do grupy (F1, D-125)

W zakładce „Dokumenty grupy” (przycisk w nagłówku, lista z wyszukiwarką i sortowaniem)
wgrywa się dokumenty do wybranej grupy: do `simplybot` tylko admin, do grupy własnej —
jej właściciel (`POST /v1/group-documents`, szczegóły w [api-reference](api-reference.md)).
PDF działa zawsze; DOCX po `BOT_CORE_GROUP_DOCS_DOCX_ENABLED=true` (wymaga Raggera z obsługą DOCX).
bot-core wysyła plik do Raggera `POST /v1/documents` z `target=group:<id>`
(`bot_core.ragger_upload.upload_pdf`) i kluczem `RAGGER_UPLOAD_API_KEY` (scope `write`;
pusty → `RAGGER_API_KEY`).

- Klucz musi mieć `write` i dostęp do grupy docelowej; inaczej Ragger zwraca 403
  (`insufficient_scope` / `target_forbidden`), a UI pokazuje „Brak uprawnień…”.
- Starszy Ragger ignoruje `target` i przypisuje grupy klucza. Dlatego po uploadzie
  bot-core sprawdza kluczem czatu `GET /v1/documents/{doc_id}`; dokument poza
  `simplybot` → `502 wrong_group`.
- Błędy są jawne, bez retry i bez fallbacku. Dokument jest wyszukiwalny w czacie dopiero
  po zakończonym indeksowaniu; upload nie uruchamia reindeksu korpusu PKOBP.

### Test kontraktowy RAG-04 (offline)

CI: `services/bot-core/tests/test_rag04_contract.py` — kształt żądania/odpowiedzi
oraz walidacja względem vendored
`services/bot-core/contracts/search.openapi.yaml` (pin Ragger API-01), przez
`httpx.MockTransport`. Bez sieci i **bez** pełnego golden/QA-22 Raggera.

```bash
uv run pytest services/bot-core/tests/test_rag04_contract.py -q
uv run pytest services/bot-core/tests/test_http_knowledge.py -q   # mapowanie Fragment→Hit
```


### EVAL-02 — tekstowy symulator LLM

`uv run python -m eval_simulator` domyślnie uruchamia SC-01…SC-06 offline.
`--stub` wymusza offline nawet przy `EVAL_SIMULATOR_LLM=1`.
Po ustawieniu `OPENROUTER_API_KEY` lokalnie w środowisku procesu można świadomie
włączyć płatny tryb przez `--llm` albo `EVAL_SIMULATOR_LLM=1` (domyślnie `0`).
Symulator nie czyta `.env` i nie używa lokalnej bazy kont, mock-banku ani Raggera;
rozmawia przez ASGI z bot-core na danych fikcyjnych. Wspólny limit obejmuje
klasyfikator, odpowiedzi LLM i rozmówcę; błąd/nieznany koszt blokuje dalsze wywołania.

```bash
uv run python -m eval_simulator --llm --scenario SC-03 --limit-usd 0.30 --max-turns 8 --name eval02-llm
```

Raport JSON/MD w `eval/simulator/reports/` zawiera wynik, powód, score, znany koszt
oraz zredagowany transkrypt. `verified=false`: deklaracja rozmówcy nie dowodzi
zmiany stanu banku. Nie wykonano live benchmarku; CI używa wyłącznie transportów
mock/offline. Szczegóły: `eval/simulator/README.md`.

## Profile bota (CORE-13) i ustawienia głosu konta (F3)

Katalog profili w SQLite (admin → **Ustawienia → Profile bota**): głos ElevenLabs, tempo
oraz opcjonalne **reguły odpowiedzi** (`voice_prompt` — nadpisanie promptu głosowego).
Puste `elevenlabs_voice_id` w profilu korzysta z `VOICE_GATEWAY_ELEVENLABS_VOICE_ID` na
bramce. Globalne prompty text/voice: panel **Prompty odpowiedzi**.

Każde konto w **Ustawienia → Głos** może nadpisać profil, voice ID i tempo
(`GET/PUT/DELETE /v1/me/voice-settings`; `null` = dziedzicz z profilu). „Zadzwoń” bierze zapisany profil.

API katalogu: `GET /v1/bot-profiles`, `GET/PUT /v1/admin/settings/bot-profiles`.

### Ustawienia głosu per konto (F3)

Każde konto może nadpisać profil, głos ElevenLabs i tempo mowy:
`GET/PUT/DELETE /v1/me/voice-settings` (`null` = dziedzicz z profilu; tempo 0.5–2.0;
PUT wymaga `X-CSRF-Token`). Prompt głosowy pochodzi wyłącznie z profilu ustawianego przez
admina — konto wybiera profil, ale nie pisze własnego promptu systemowego.

Gateway przy każdym połączeniu pyta `GET /v1/me/voice-settings/effective[?profile_id=]`
(kolejność: jawny wybór w UI > profil konta > domyślny; głos/tempo: konto > profil) i
zakłada rozmowę z rozstrzygniętym `profile_id`. `VOICE_GATEWAY_ELEVENLABS_VOICE_ID` jest
tylko ostatnim fallbackiem, gdy ani konto, ani profil nie mają głosu.
Nieznany jawny `profile_id` kończy połączenie kodem `conversation_unavailable`.
Zmiana względem CORE-13: rozmowa bez wybranego profilu używa głosu profilu domyślnego,
jeśli ten go ma; wcześniej zawsze brała zmienną środowiskową.

## Gemini Live (VA-11 / D-109)

Drugi tryb rozmowy głosowej (speech-to-speech), wybierany per rozmowa; domyślny tryb konta
ustawiasz w UI: Ustawienia → Głos. Wymaga tylko bot-core (bez gateway):

```bash
read -rs 'GEMINI_API_KEY?Gemini API key: '   # lokalnie, bez zapisu w historii
export GEMINI_API_KEY
# opcjonalnie: GEMINI_LIVE_MODEL (domyślnie gemini-4-live), GEMINI_LIVE_LANGUAGE (pl-PL; puste = bez języka),
# VOICE_GATEWAY_MAX_CALL_S (180)
```

Klucz zostaje na serwerze; przeglądarka dostaje token jednorazowy. Bez klucza
`POST /v1/live/sessions` zwraca 503. Szczegóły: [Voice gateway](voice-gateway.md#tryb-gemini-live-va-11--d-109).

## S3 — ElevenLabs STT/TTS (VA-03 / VA-04)

Gateway z PR VA-01/VA-02 uruchamiaj w osobnym terminalu:

```bash
uv sync --locked
# Wpisz klucz lokalnie bez zapisywania wartości w historii poleceń:
read -rs 'VOICE_GATEWAY_ELEVENLABS_API_KEY?ElevenLabs API key: '
export VOICE_GATEWAY_ELEVENLABS_API_KEY
export VOICE_GATEWAY_STT_BACKEND=elevenlabs
export VOICE_GATEWAY_TTS_BACKEND=elevenlabs
export VOICE_GATEWAY_ELEVENLABS_VOICE_ID='ID_GLOSU_PL_Z_PANELU_ELEVENLABS'
uv run python -m voice_gateway
```

`read -rs` powyżej to składnia zsh. Klucz jest po stronie serwera, nigdy w UI.
Można ustawić zmienne lokalnie zgodnie z `.env.example`; nie commituj klucza.
Bot-core musi działać pod `VOICE_GATEWAY_BOT_CORE_URL` (domyślnie
`http://127.0.0.1:8080`), a klient WS musi przekazać cookie sesji, zaufany Origin
oraz CSRF zgodnie z `docs/voice-gateway.md`. Endpoint zdrowia: port 8002 `/health`.
Głos wybierz w panelu ElevenLabs z obsługą języka polskiego i uprawnieniami
konta do jego użycia. Model TTS: `eleven_flash_v2_5`, `language_code=pl`.

Kontrakt audio UI ↔ gateway (D-95) oraz backend `elevenlabs`:

- UI → gateway / STT: surowe PCM signed 16-bit little-endian, mono, **16 kHz**,
  bez WAV/WebM. Każda binarna ramka musi zawierać pełne próbki (parzysta liczba
  bajtów). UI resampluje mikrofon przez AudioWorklet do 16 kHz.
  Gateway wysyła ramki na bieżąco do `scribe_v2_realtime`, język `pl`;
  Maksymalnie **30 sekund audio na wypowiedź** (960000 bajtów); przekroczenie
  kończy sesję `speech_unavailable`, bez wysyłania nadmiarowej ramki. Limit
  zapobiega automatycznemu segmentowaniu providera po około 36 sekundach.
  Koniec wypowiedzi: domyślnie VAD w gateway (D-96); opcjonalnie
  `end_of_speech` przy `VOICE_GATEWAY_UTTERANCE_END=signal` robi ręczny commit.
  Częściowe transkrypty nie uruchamiają tury. Pewność ASR jest `null` (provider jej nie zwraca).
- TTS (gateway → UI): surowe PCM16 LE mono **24 kHz**. Po `sentence`/`filler`
  przychodzi **wiele** ramek binarnych, przesyłanych w kolejności bez buforowania
  całego zdania. Fragment transportu nie musi kończyć się na granicy próbki —
  dekoder klienta powinien zachować ewentualny ostatny bajt do następnego fragmentu.
- Limity ramek/wypowiedzi/sesji z VA-02 obowiązują przed wysłaniem do STT.
  `VOICE_GATEWAY_SPEECH_TIMEOUT_S=30` ogranicza operacje STT i cały strumień TTS.
  `VOICE_GATEWAY_MAX_CALL_S=180` ogranicza całą rozmowę: limit w trakcie odpowiedzi
  dokańcza ją (do `VOICE_GATEWAY_CALL_GRACE_S=20`), potem pożegnanie z informacją o limicie i rozłączenie.
  Wypełniacz „Chwileczkę, sprawdzam” pojawia się tylko przy pobieraniu wiedzy i nie da się go przerwać szumem.
  Błąd, limit providera, timeout lub niepoprawne audio kończą sesję kodem
  `speech_unavailable` / WS 1011. Nie ma ponowień płatnych wywołań.

Turn-taking (zmienne z `.env.example`):

| Zmienna | Domyślnie | Znaczenie |
|---|---|---|
| `VOICE_GATEWAY_MAX_CALL_S` | `180` | limit całej rozmowy (s) od `ready`; potem pożegnanie i close |
| `VOICE_GATEWAY_CALL_GRACE_S` | `20` | ile s po limicie wolno dokończyć odpowiedź w toku |
| `VOICE_GATEWAY_UTTERANCE_END` | `vad` | `vad` = cisza PCM kończy wypowiedź; `signal` = UI wysyła `end_of_speech` |
| `VOICE_GATEWAY_VAD_SILENCE_MS` | `600` | cisza po mowie (ms), zakres 100–5000 |
| `VOICE_GATEWAY_VAD_ENERGY_THRESHOLD` | `400` | próg średniej \|próbka\| (PCM s16) |
| `VOICE_GATEWAY_BARGE_MIN_BYTES` | `1` | min. bajtów audio w trakcie TTS, by uznać barge-in |

Domyślnie oba backendy są `stub` i nie używają sieci. Gdy wybrano `elevenlabs`,
ale brakuje klucza, gateway uruchamia stub z ostrzeżeniem technicznym; brak
voice ID pozostawia stub TTS. Stub interpretuje audio jako tekst UTF-8 i zwraca
tekst UTF-8 — to tryb developerski, nie dekoder PCM ani zastępcze rozpoznawanie
mowy. Nie maskuje awarii skonfigurowanego providera w trakcie rozmowy.

Audio, tekst oraz treść błędów providera nie trafiają do logów gateway.
Logger protokołu STT jest wyciszony także przy globalnym DEBUG (nagłówki WS
zawierają klucz). Gateway filtruje również DEBUG/TRACE transportów Uvicorn/
websockets po stronie klienta i httpcore po stronie TTS (błędy protokołu mogą
zawierać dane providera); techniczne INFO i ostrzeżenia pozostają dostępne. Dane audio/tekst są przesyłane do ElevenLabs; lokalny brak
logów nie oznacza zerowej retencji po stronie providera. Używaj fikcyjnych danych
zgodnie z ADR 0001; sprawdź ustawienia retencji konta przed użyciem innych danych.
### Weryfikacja offline i ryzyka

```bash
uv run pytest voice/gateway/tests -q
uv run ruff check voice/gateway
uv run mypy voice/gateway
```

CI blokuje prawdziwą sieć (`conftest.py`); testy używają `httpx.MockTransport`,
fake WebSocket i syntetycznego PCM. Nie wykonują płatnego smoke testu ani nie
potwierdzają jakości rozpoznawania/wymowy wybranego głosu. Ręczna rozmowa z
kluczem wymaga osobnego, świadomego uruchomienia lokalnego klienta audio.

Ryzyka zgodne z `docs/testing-strategy.md` (oceny robocze, bez obniżania głębokości):

| Scenariusz / źródło | Wpływ | Prawdopodobieństwo | Test |
|---|---|---|---|
| Użytkownik czeka na całe audio zamiast streamingu — VA-03/04, R-13 | średni | średnie (nowy provider) | PCM wysłane przed commitem; pierwszy fragment TTS przed końcem odpowiedzi; integracja WS→bot-core |
| Provider milczy lub zrywa połączenie — R-11 | średni | średnie (sieć) | timeout STT/TTS, zamknięcie transportu; jawny błąd WS |
| Nadużycie: treść błędu ujawnia audio, transkrypt lub klucz — ADR 0001, R-09 | wysoki | średnie (nowy transport) | syntetyczny sekret w błędzie, brak treści w logach/ramce błędu; wyciszony logger WS |
| Brak klucza blokuje lokalny start — zatwierdzony fallback | niski | średnie | wybór stubów bez klucza |
| Nadużycie: zbyt duże audio zużywa kredyt — limity VA-02 | wysoki | średnie | istniejące testy limitów gateway; odrzucenie przed providerem |

### Token serwisowy (VA-10)

Ustaw ten sam losowy sekret w `BOT_CORE_GATEWAY_TOKEN` (bot-core) i
`VOICE_GATEWAY_SERVICE_TOKEN` (gateway). Przekaż go wyłącznie procesom
serwerowym. W deployu użyj HTTPS lub prywatnego, chronionego transportu.
Gateway dołącza nagłówek `X-Gateway-Token` do sesji konta i tokenu CSRF.
Bot-core w produkcji odrzuca operacje gateway kodem 403 również przy pustej
konfiguracji. Lokalnie pozostawienie obu zmiennych pustych włącza demo z sesją.

### Osobna instancja

Przykład z UI na 15173 i gateway na 18002. W osobnych terminalach z katalogu repozytorium:

```bash
VOICE_GATEWAY_ALLOWED_ORIGINS='["http://127.0.0.1:15173"]' uv run uvicorn voice_gateway.app:create_app --factory --port 18002
cd ui && SIMPLYBOT_DEV_GATEWAY_URL=http://127.0.0.1:18002 npm run dev -- --port 15173
```

Dla osobnego bot-core ustaw również `VOICE_GATEWAY_BOT_CORE_URL` w procesie gateway
i `SIMPLYBOT_DEV_BOT_CORE_URL` w procesie Vite. Obie zmienne powinny wskazywać
ten sam adres. Wejdź na http://127.0.0.1:15173 i zaloguj się.

### Historia klasyfikatora

`BOT_CORE_CLASSIFIER_HISTORY_TURNS=5` określa liczbę zakończonych wymian klient–bot (0–5, zero wyłącza historię). Bot redaguje każdą wiadomość przed skróceniem do 320 znaków. W Debug → Klasyfikator → input.history widać blok kontekstu. Drex shadow ocenia bieżącą wypowiedź, co zachowuje porównywalność z wcześniejszymi pomiarami. Podczas aktywnej operacji wykrywanie jej przerwania również korzysta z bieżącej wypowiedzi.

## Konsola logów admina (widok „Logi”)

- `BOT_CORE_VOICE_GATEWAY_URL` — adres bramki dla bot-core (lokalnie `http://127.0.0.1:8002`);
  pusty wyłącza zakładkę Voice gateway. Poza loopbackiem (np. Docker Compose) ustaw też
  `BOT_CORE_GATEWAY_TOKEN` i `VOICE_GATEWAY_SERVICE_TOKEN` (ta sama wartość).
- Zakładka Mock bank korzysta z `BOT_CORE_MOCK_BANK_URL` i `BOT_CORE_MOCK_BANK_TOKEN`.
- Zakładka Ragger wymaga, by klucz `RAGGER_API_KEY` miał scope `logs`.
