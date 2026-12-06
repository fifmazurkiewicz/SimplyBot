# ADR 0001 — Granice serwisów, kontrakty narzędzi i budżet latencji (Track A)

- **Status:** Przyjęta (właściciel, 2026-11-29)
- **Data:** 2026-11-29 (rewizja po review REV-001…REV-015)
- **Zadanie:** SH-04 · kontekst: `.agent/context/archive/sh-03-04-frame-adr/`
- **Opiera się na:** `docs/vision.md` D-02, D-04, D-05, D-12, D-14, D-15,
  D-18, D-22–D-24, D-28, D-29, D-35, D-36, D-39, D-44, D-46, D-47, D-58,
  D-61–D-65, D-71–D-73, D-75
- **Propozycje autora** (nie wynikają z decyzji, wymagają akceptacji): wartości
  liczbowe w §4 i §5, porty i nazwa `voice/gateway` w §6.

## Kontekst

Track A to własny stos: bot-core (logika), mock-bank (akcje na fikcyjnych
danych), Ragger (wiedza, osobne repo) i voice gateway z ElevenLabs tylko jako
STT/TTS. Te same zasady obowiązują w czacie tekstowym i w głosie (D-64). Przed
kodem potrzebujemy stałych granic i kontraktów, żeby MIG-02, MB-01, CORE-* i
VA-* mogły powstawać niezależnie.

## Decyzja

### 1. Granice i dane przechodzące przez nie

```
UI (React) ──tekst + sesja──────────────────────┐
UI ──audio WS + sesja──► voice gateway ──tekst──► bot-core ──/v1/tools/*──► mock-bank (SQLite)
                          (ElevenLabs STT/TTS)    │
                                                  ├──/search──► Ragger (grupa „simplybot”)
                                                  ├──► OpenRouter (LLM: klasyfikacja, odpowiedź; Drex Max)
                                                  └──► Langfuse (trace), Sentry (błędy), magazyn rozmów
```

| Granica | Przechodzi | Nie przechodzi |
|---|---|---|
| UI → bot-core | tekst tury, `persona_id`, `profile_id`, kanał, sesja zalogowanego konta (D-61) | audio |
| UI → voice gateway → bot-core | audio tylko do gateway; do bot-core tekst tury (po STT), pewność ASR, zdarzenia barge-in, przekazana sesja konta; w drugą stronę zdania do TTS | decyzje biznesowe |
| bot-core → mock-bank | nazwa narzędzia, parametry z walidacją, `conversation_id`, `persona_id` | SQL, tekst od użytkownika |
| mock-bank → bot-core | **zamaskowane** pola i dane strukturalne (np. karta `*4321`, `card_ref`) | pełne numery kart, PIN, CVV, hasła, gotowe zdania do rozmówcy |
| bot-core → LLM | wypowiedź (po redakcji PII), historia rozmowy, zamaskowane wyniki narzędzi z bieżącej tury, fragmenty z Raggera | profil persony, surowe rekordy mock-banku (D-71), `confirmation_id` |
| bot-core → Ragger | zapytanie po redakcji PII, grupy, `trace_id` | historia rozmowy (§3), dane z mock-banku |
| bot-core → Langfuse | trace etapów, decyzje intencji, transkrypt **po redakcji PII** | audio, sekrety |
| bot-core → Sentry | tylko metadane techniczne z allowlisty (AGENTS.md): typ błędu, etap, wersja | treść rozmowy, parametry narzędzi, transkrypty |
| magazyn rozmów (bot-core; gateway przekazuje mu nagranie) | transkrypt po redakcji PII, nagranie audio (D-65, D-72) | — |

Zasady:
- Dialog, polityki i decyzje „akcja / wiedza / eskalacja” należą tylko do
  bot-core (D-04). Voice gateway nie podejmuje decyzji biznesowych.
- Ragger nie zna rozmowy ani akcji; mock-bank nie zna dialogu (zwraca dane,
  zdania renderuje bot-core).
- Bez weryfikacji dzwoniącego: `persona_id` z UI („dzwonię jako”) jest jedyną
  tożsamością klienta w rozmowie (D-15, D-28). Tożsamość **konta** SimplyBota
  (D-61) to osobna rzecz: kto prowadzi rozmowę i kto ją potem ogląda.
- **Redakcja PII:** numery kart, IBAN, PESEL, e-mail i telefon podane przez
  rozmówcę są redagowane w transkrypcie, logach i promptach. Gdy rozmówca sam
  podyktuje numer karty, bot go nie powtarza i mówi, że nie jest potrzebny
  (D-05). **Nagrania audio nie da się zredagować** — przy fikcyjnych danych i
  braku retencji (D-72) to świadomie przyjęte; wraca w OPS-02.

### 2. Kontrakt tury (czat i głos jednakowo)

- **Uwierzytelnienie:** każde wywołanie wymaga sesji zalogowanego konta
  SimplyBota (D-61, CORE-14). Rozmowa jest przypisana do konta, które ją
  założyło; tury, `/interrupt` i podgląd cudzej rozmowy → 404 (poza adminem przy
  podglądzie). Voice gateway woła bot-core z tokenem serwisowym **i** przekazaną
  sesją konta, więc znajomość `conversation_id` nie wystarcza.
- `POST /v1/conversations` `{channel: "text"|"voice", persona_id, profile_id}`
  → `{conversation_id, greeting}`; bot zaczyna od „W czym mogę pomóc?” (D-33).
  Kanał jest stały dla rozmowy (D-73).
- `POST /v1/conversations/{id}/turns` `{text, asr_confidence?}` → strumień SSE:
  - `sentence` — kolejne zdanie gotowe do TTS/wyświetlenia (bez markdown,
    kwoty i numery w formie do odczytu),
  - `filler` — fraza wypełniająca (patrz §5),
  - `final` — `{intent, route: "action"|"knowledge"|"meta"|"escalation",
    citations[], end_conversation, escalation_reason?}`.
- Przerwanie (barge-in, D-36): `POST /v1/conversations/{id}/interrupt` zapisuje,
  które zdania nie zostały wypowiedziane; bot-core nie zakłada, że użytkownik
  je usłyszał.
- Kontrakt jest wewnętrzny; szczegóły pól ustala CORE-11 / VA-02 w OpenAPI.

### 3. Kontrakt bot-core → Ragger (wiedza)

Ragger wołamy **w trasie `knowledge`**, czyli przy intencjach, które nie są
akcjami (D-58 doprecyzowuje „wszystkie” z D-38/D-44), w grupie „simplybot”
(D-62), wyłącznie `POST /v1/search` (D-39). Trasy `meta` (powitanie, powtórz,
podziękowanie) i `escalation` nie wołają Raggera (D-84). **Domyślnie** bot-core
używa `HttpKnowledgeClient` (`BOT_CORE_KNOWLEDGE_CLIENT=http`) z
`RAGGER_BASE_URL` i `RAGGER_API_KEY` jako `Authorization: Bearer` (+ legacy
`X-API-Key`) (D-85, stan po S4). `FakeKnowledgeClient` włącza się jawnie
(`fake`) w CI/offline. Odpowiedź generuje bot-core własnym promptem z profilu
oraz `prompts/answer_rules.txt` (D-44, D-60, F4); kwoty tylko z cytowanych
fragmentów (F2). Upload admina (F1): `POST /v1/admin/group-documents` → Ragger
`POST /v1/documents` z `target=group:simplybot`.

Interfejs w bot-core (port), niezależny od transportu:

```text
class KnowledgeClient(Protocol):
    async def search(self, query: str, *, groups: list[str], top_k: int,
                     trace_id: str) -> SearchResult: ...

SearchResult = {status: "ok"|"no_evidence"|"unavailable",
                hits: [{doc_id, title, text, locator, score}],
                ragger_trace_id: str | None,
                raw_response: dict | None}
```

- `HttpKnowledgeClient`: `POST {RAGGER_BASE_URL}/v1/search` (JSON),
  `scope.group_ids` = grupy (zawsze `simplybot` w turze), mapuje na
  `SearchResult`; `abstain` / `clarify` / `refuse` / 0 hitów → `no_evidence`.
- `FakeKnowledgeClient`: fixture'y z pliku; testy i lokalny offline przy
  `BOT_CORE_KNOWLEDGE_CLIENT=fake`.
- **Pola zapytania i odpowiedzi są zakładane** do czasu kontraktu z ADR
  Raggera (Ragger SH-04, API-01). Rozbieżności zgłaszamy właścicielowi, repo
  Raggera nie zmieniamy.
- Router Raggera może zwrócić `clarify`/`refuse` albo 0 fragmentów (Ragger
  D-80, D-91) → `status: "no_evidence"` → bot mówi, że nie ma tej informacji,
  i proponuje konsultanta. Nie zgaduje.
- Zapytanie to **samodzielne pytanie** przygotowane przez bot-core (pole
  `search_query` w structured output klasyfikatora), bez historii rozmowy.
- Przed wysłaniem bot-core redaguje PII w zapytaniu (Ragger loguje pełną treść
  w Langfuse, Ragger D-93).
- Timeout patrz §5; **jedna próba, bez retry** (latencja w głosie) →
  `status: "unavailable"`, komunikat „nie mogę teraz tego sprawdzić”, log + Sentry.
- Cytowanie: `title` (+ `locator`) w głosie krótko, w czacie odnośnik (D-63).

### 4. Kontrakt narzędzi bot-core → mock-bank (akcje)

Narzędzie to endpoint z parametryzowanym zapytaniem; LLM wybiera narzędzie i
parametry, nigdy nie pisze SQL (D-75). Lista narzędzi: `docs/actions.md`.

**Kto co może:** LLM dostaje listę narzędzi **tylko w trasie `action`** i może
wywołać wyłącznie odczyty i `prepare`. `commit` nie jest narzędziem LLM — woła
go wyłącznie maszyna stanów bot-core (CORE-06).

- **Odczyt:** `POST /v1/tools/{name}` (np. `list_cards`, `get_balance`).
- **Zmiana stanu — dwufazowo:**
  1. `POST /v1/tools/{name}/prepare` → `{confirmation_id, effect}`, gdzie
     `effect` to dane strukturalne skutku (np. `{action: "block_card",
     mode: "permanent", card: {type: "debit", last4: "4321"}}`). Zdanie do
     rozmówcy („Zastrzegam kartę debetową kończącą się na 4321. Czy mam to
     zrobić?”, forma neutralna) renderuje bot-core z szablonu flow. `confirmation_id` zostaje w
     stanie flow, **nigdy nie trafia do promptu**.
  2. Maszyna stanów woła `POST /v1/tools/{name}/commit` `{confirmation_id}`
     tylko gdy: (a) pytanie potwierdzające zostało w całości wypowiedziane lub
     wyświetlone (nie ma go w zapisie `/interrupt`), (b) **następna** tura
     użytkownika została sklasyfikowana jako zgoda, (c) nic innego się w
     międzyczasie nie wydarzyło (zmiana tematu anuluje potwierdzenie).
- **Ważność `confirmation_id`** **[propozycja: 5 min]**: związany z rozmową,
  personą i parametrami; pierwszy udany `commit` go konsumuje. Ponowny `commit`
  z tym samym id zwraca zapisany wynik (idempotencja, także po upływie 5 min);
  `commit` nieużytego id po 5 min → `confirmation_expired`.
- **Niepewny wynik:** gdy `commit` przekroczy timeout, bot-core raz pyta
  `GET /v1/confirmations/{confirmation_id}` o stan. Jeśli nadal nieznany, bot
  mówi, że nie ma pewności, czy operacja się wykonała, i proponuje konsultanta —
  nigdy nie twierdzi, że akcja się nie udała, i nie ponawia jej sam.
- **Akcje złożone** (A-26, A-27: kilka blokad naraz): jedno narzędzie złożone
  (np. `protective_lock`) z jednym `prepare`/`commit`, wykonywane atomowo w
  jednej transakcji SQLite. Jedno „tak” obejmuje cały wymieniony zakres.
- **Nagłówki:** `X-Conversation-Id`, `X-Persona-Id` (= `customers.id`),
  `Authorization: Bearer <MOCK_BANK_TOKEN>` (token serwisowy, tylko między
  bot-core a mock-bankiem).
- **Parametry:** walidowane przez Pydantic; obiekty wskazywane przez
  nieprzezroczyste referencje (`card_ref`, `account_ref`), które nie zawierają
  fragmentów numerów — nigdy przez numer karty czy IBAN.
- **Właściciel obiektu:** mock-bank sprawdza, że obiekt należy do `persona_id`;
  bot-core sprawdza to drugi raz na podstawie wcześniejszego wyniku `list_*`.
- **Maskowanie:** mock-bank zwraca pola już zamaskowane; bot-core przed
  przekazaniem do LLM maskuje ponownie (obrona w głąb).
- **Odpowiedź:** `{ok: true, data}` albo `{ok: false, error: {code}}`, kody:
  `validation_error`, `not_found`, `not_owner`, `invalid_state` (np. odblokowanie
  zastrzeżonej karty), `confirmation_required`, `confirmation_expired`.
  bot-core tłumaczy kod na zdanie dla użytkownika; nie pokazuje treści błędu.
- **Audyt:** każdy `prepare`, `commit` i każda odmowa trafiają do `audit_log`
  (`conversation_id`, `persona_id`, narzędzie, parametry po maskowaniu, wynik,
  czas). Odczyty też, bez danych wynikowych.
- Track B nie używa mock-banku (D-25, D-75).

### 5. Budżet latencji

W MVP nie ma celu latencji (D-35); budżet to **punkty pomiaru i twarde
timeouty**, żeby rozmowa nigdy nie zawisła. Każdy timeout liczony jest od
startu danego etapu w bot-core; `filler` i `generate` — od przyjęcia tury przez
bot-core. **[propozycja: wartości startowe]**

| Etap (span w Langfuse) | Timeout / próg | Po przekroczeniu |
|---|---|---|
| `stt` (koniec mowy → tekst) | mierzony | — |
| `classify_llm` | 2 s | prośba o powtórzenie; **nie** liczy się do „2× niezrozumienie → eskalacja” (to awaria techniczna, liczona osobno: 2 z rzędu → komunikat i propozycja konsultanta) |
| `classify_drex` | równolegle, nie blokuje | spóźniony wynik tylko do logu (D-47) |
| `ragger_search` | miękki budżet 2 s (flaga `ragger_over_budget_ms`, D-103); twardy timeout 15 s | budżet: tylko diagnostyka, odpowiedź powstaje; timeout: `unavailable` (§3) |
| `tool_call` (odczyt, `prepare`) | 2 s | komunikat o problemie technicznym, propozycja konsultanta |
| `tool_call` (`commit`) | 2 s | „niepewny wynik” (§4) |
| `generate` (pierwsze zdanie; cała tura) | 30 s od przyjęcia tury (ochrona przed zawieszeniem; było 4 s) | komunikat o problemie technicznym |
| `filler` | 700 ms od przyjęcia tury bez pierwszego zdania | fraza „chwileczkę, sprawdzam” (VA-06) |
| `tts_first_audio` | mierzony | — |
| `turn_total` (koniec mowy → pierwszy dźwięk) | mierzony, raportowany | — |

Wartości są konfigurowalne; zmieniamy je na podstawie pomiarów VA-07.

### 6. Stos i układ (potwierdzenie D-18 z jedną zmianą nazwy)

Python 3.12, uv workspace: `services/bot-core`, `services/mock-bank`, później
`voice/gateway` (VA-02) i `voice/elevenlabs` (konfiguracja Track B, EB-02).
**[propozycja]** D-18 mówi `voice/native`; po D-23 Track A nie jest „native”,
tylko własnym gateway z ElevenLabs STT/TTS, stąd nazwa `voice/gateway`.
FastAPI + pydantic-settings. **[propozycja]** Porty lokalne: bot-core 8000,
mock-bank 8001, voice gateway 8002, UI 5173; Ragger pod `RAGGER_BASE_URL`.
Lokalnie bez obowiązkowego Dockera; compose jako wygoda (SH-06).

## Alternatywy odrzucone

- **Ragger `/answer` dla bota** — odrzucone w D-39 (jeden styl bota).
- **Jednofazowe narzędzia z flagą `confirmed=true`** albo `commit` jako narzędzie
  LLM — LLM mógłby „potwierdzić” sam w tej samej turze; `commit` tylko z maszyny
  stanów po zgodzie w kolejnej turze przenosi egzekwowanie do kodu.
- **Zdanie potwierdzające z mock-banku** — łamie granicę „mock-bank nie zna
  dialogu” i blokuje profile/tryby kanału.
- **Historia rozmowy w `/search`** (Ragger API-09, Q-26) — bot-core i tak ma
  kontekst i klasyfikator; samodzielne zapytanie upraszcza kontrakt i nie
  wysyła rozmowy do drugiego serwisu.
- **Retry przy błędzie Raggera lub `commit`** — wydłuża ciszę w głosie, a przy
  `commit` grozi podwójną akcją; wolimy jawny komunikat.
- **bot-core jako custom LLM dla ElevenLabs (wariant A3)** — nieaktualny po
  D-23 (w Track A ElevenLabs to tylko STT/TTS).

## Konsekwencje

- MB-01 implementuje `prepare/commit`, `GET /v1/confirmations/{id}`, narzędzia
  złożone, `confirmation_id` i `audit_log` z testami; `docs/actions.md` opisuje
  ten przepływ.
- CORE-06 jako jedyny woła `commit`; CORE-02 zwraca `search_query`.
- CORE-14 (konta) dostarcza sesję wymaganą w §2. Do czasu CORE-14 bot-core działa
  w jawnym trybie deweloperskim (`environment=local`, nasłuch tylko na 127.0.0.1,
  jedno stałe konto deweloperskie); tryb ten jest wyłączony poza `local`.
- RAG-01 może ruszyć przed Ragger API-01 na `FakeKnowledgeClient`; przełączenie
  na HTTP wymaga tylko adaptera i testu kontraktowego (RAG-04).
- SH-10 dodaje `RAGGER_BASE_URL`, `RAGGER_API_KEY`, `MOCK_BANK_URL`,
  `MOCK_BANK_TOKEN` i timeouty.
- SH-07 przejmuje scenariusze nadużyć: samodzielne potwierdzenie przez LLM,
  cudza rozmowa (`conversation_id`), PII w transkrypcie i Sentry.

## Otwarte (poza tym ADR)

- Rozbieżności z Raggerem (klucze API i grupy w P1, SSE, `scope` vs `groups`,
  router, historia, pełna treść w Langfuse) — zgłoszone właścicielowi; lista w
  `.agent/context/archive/sh-03-04-frame-adr/research.md`. Do zamknięcia w
  ADR Raggera (Ragger SH-04).
- A-14 „Numer konta” i CORE-08 „IBAN do odczytu” (A-14 w P1, CORE-08 w MVP) wymagają odczytu pełnego
  IBAN persony, a D-71 mówi „zawsze zamaskowane” — do rozstrzygnięcia przed A-14.
