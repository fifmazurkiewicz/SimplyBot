# API bot-core

Kontrakt tury wspólny dla czatu i głosu (ADR 0001 §2, D-78). Konta SimplyBota
(CORE-14, D-61/D-83): sesja w cookie `sb_session` + CSRF `X-CSRF-Token`.
Pełny schemat: `http://127.0.0.1:8080/docs`.

Stary prototyp usunięty w MIG-03 — zob. `docs/development.md` (notka historyczna).

## `GET /health`

`200 {"status": "ok", "service": "bot-core"}`

## Auth (CORE-14)

- `POST /v1/auth/login` `{login, password}` → `200` me + cookie sesji/CSRF; `401` złe dane; `429` + `Retry-After` przy blokadzie.
- `POST /v1/auth/logout` → `204` (wymaga CSRF).
- `GET /v1/me` → `{id, login, role, must_change_password}`.
- `POST /v1/auth/password` `{current_password, new_password}` → nowe cookie; min. 12 znaków.
- `GET /v1/accounts` (admin) → `200 {"accounts": [{"id", "login", "role", "must_change_password"}]}`; `403` dla `user` (#72).
- `POST /v1/accounts` (admin) `{login, password, role?, must_change_password?}`.

Konto z `must_change_password=true` może odczytać `/v1/me`, zmienić hasło albo się wylogować; pozostałe chronione operacje zwracają `403 password_change_required`. UI otwiera ekran zmiany hasła przed czatem. Błędy walidacji nie zawierają wejściowych wartości ani kontekstu. Limit IP korzysta z peer ASGI; raw `X-Forwarded-For` nie jest zaufany.

Mutacje poza loginem wymagają nagłówka `X-CSRF-Token` (= cookie `sb_csrf`).

## `POST /v1/conversations`

Wymaga sesji. Body: `{"channel": "text" | "voice", "persona_id"?: string ≤ 64, "profile_id"?: string ≤ 64}`.
Kanał jest stały dla rozmowy (D-73). Brak `persona_id` → domyślna persona z katalogu (D-71).
Rozmowa należy do zalogowanego konta; cudza → `404`.

`201 {"conversation_id": "<uuid4 hex>", "greeting": "Dzień dobry, tu SimplyBot. W czym mogę pomóc?", "persona_id": "pers_lena", "product_id": null}` ·
`401` bez sesji · `422` przy złym lub brakującym `channel` albo nieznanym `persona_id`.
`product_id` — slot produktu sesji (`docs/products-catalog.md`); przy create zawsze `null`.

## `GET /v1/personas`

Lista person do wyboru „dzwonię jako” (D-28, D-66). Bez e-maila/telefonu — tylko metadane UI.

`200 {"personas": [{"id", "name", "persona_key", "default"}], "default_persona_id": "pers_lena"}`

## `GET /v1/escalations`

Zgłoszenia eskalacji w pamięci procesu (CORE-09, D-46; podgląd UI → CORE-12). Tylko **admin**; local/test.

`200 {"escalations": […]}` · `403` dla `user` · `401` bez sesji · `404` poza local/test.

Powody m.in. `fraud_report`, `caller_anger`, `misunderstanding`, `human_agent`. Transkrypt po redakcji PII.

## `GET/PUT/DELETE /v1/me/voice-settings` i `GET …/effective` (F3 / VA-09)

Ustawienia głosu per konto. Wymaga sesji; CSRF na mutacjach. `null` w polu =
dziedzicz z profilu bota (katalog CORE-13). Tempo `speech_rate` w zakresie katalogu
(0.5–2.0).

- `GET /v1/me/voice-settings` → `{profile_id, elevenlabs_voice_id, speech_rate}` (każde
  może być `null`).
- `PUT /v1/me/voice-settings` → zapis nadpisań; `422 invalid_voice_settings` przy
  nieznanym `profile_id` lub złym tempie.
- D-127: ciało GET/PUT ma też `live` (`voice_name`, `language_code`, `silence_ms` 200–2000,
  `start_sensitivity`/`end_sensitivity` low|high, `pace` slow|normal|fast; `null` = domyślne;
  nieznane pola i wartości spoza białej listy → 422). `GET /v1/live/options` zwraca tę listę.
- `DELETE /v1/me/voice-settings` → `204`, wraca do dziedziczenia z profilu.
- `GET /v1/me/voice-settings/effective[?profile_id=]` → `{profile_id, elevenlabs_voice_id,
  speech_rate}` po resolve (gateway przy „Zadzwoń”); `404` przy nieznanym profilu.

Głos i tempo jednej rozmowy oraz weryfikacja ręcznego ID głosu są po stronie voice gateway:
[voice-gateway.md](voice-gateway.md#ręczne-id-głosu-i-nadpisania-rozmowy).

## Grupy dokumentów użytkowników (D-125)

Rejestr grup i członkostwo żyją w SQLite kont bot-core; treść w Raggerze. Grupa bazowa
`simplybot` (D-62) istnieje zawsze: czytają ją wszyscy, zarządza admin. Brak dostępu do grupy i brak
samej grupy dają to samo `404 group_not_found`. Mutacje wymagają CSRF.

- `GET /v1/me/groups` → `{"groups":[{"group_id","name","access":"admin|owner|member|default","is_default"}],"default_group"}`;
  admin dostaje wszystkie grupy.
- `PUT /v1/me/groups/default` `{"group_id"}` → `204`; `404` dla grupy bez dostępu.
- `POST /v1/groups` `{"name"}` → `201` grupa (`access: owner`); id = slug nazwy. Najpierw
  `POST /v1/groups` w Raggerze (scope `groups`, PR #274), potem rejestr. Błędy: `409 group_exists`
  (także `simplybot`), `409 group_limit_exceeded` (10 na właściciela), `422 invalid_name`,
  `403 forbidden` (klucz bez scope `groups`), `502 ragger_unavailable`.
- `GET|POST /v1/groups/{id}/members` (`{"login"}` → `201`), `DELETE …/members/{account_id}` → `204`:
  właściciel i admin; członek bez uprawnień `403`, obcy `404`; `404 account_not_found`,
  `409 owner_not_removable`, `409 default_group_protected`.
- `GET /v1/admin/groups` (admin) → wszystkie grupy z członkami.
- `DELETE /v1/admin/groups/{id}?confirm={id}` (admin) → `204`; bez `confirm` `422 confirmation_required`;
  Ragger kasuje kaskadowo dokumenty i chunki, błąd Raggera zostawia rejestr (można ponowić);
  `409 default_group_protected` dla `simplybot`.
- `POST /v1/conversations` przyjmuje `doc_group` (domyślnie z `/v1/me/groups/default`) i zwraca je;
  `PUT /v1/conversations/{id}/doc-group` zmienia grupę w trakcie. Tak samo `doc_group` w starcie
  gateway głosu i w `POST /v1/live/sessions`. Dostęp sprawdzany przy tworzeniu, zmianie i każdej turze
  (utrata członkostwa → wyszukiwanie wraca do `simplybot`). Lista admina, eksport RODO i Debug
  (`ragger.request.groups`) pokazują grupę.

## `/v1/analyze-reindex/…` — „Analizuj i reindeksuj” (D-153)

Proxy do sesji Raggera (kontrakt: Ragger `docs/api/analyze-reindex.openapi.yaml`). Tylko właściciel
grupy lub admin; grupa bazowa tylko admin. Żądania inne niż `GET` wymagają `X-CSRF-Token`.

- Zakres grupy: `/v1/analyze-reindex/groups/{group_id}/sessions[...]`.
- Zakres dokumentu: `/v1/analyze-reindex/groups/{group_id}/documents/{doc_id}/sessions[...]` — konto
  musi zarządzać wszystkimi grupami dokumentu.
- Przekazywane są tylko ścieżki z kontraktu. Start przyjmuje wyłącznie `max_cost_usd` (modele ustawia
  operator Raggera). `GET …/events` to SSE (`after_seq`, `Last-Event-ID`).
- Błędy: `detail` = kod Raggera (np. `revision_conflict`, `cost_not_confirmed`, `feature_disabled`);
  `401` i `5xx` z Raggera → `502 ragger_unavailable`.

## `GET/POST /v1/group-documents` i `GET …/jobs/{job_id}` (F1)

Dokumenty wybranej grupy (`?group_id=`, domyślnie `simplybot`; proxy → Ragger `POST /v1/documents` z
`target=group:<id>`, klucz `RAGGER_UPLOAD_API_KEY` albo `RAGGER_API_KEY`; klucz musi mieć tę grupę
przypiętą). Lista: właściciel, członek i admin; upload: właściciel i admin. Grupa bazowa tylko
**admin** (`403` dla `user`), cudza grupa `404`, `401` bez sesji. CSRF jak
inne mutacje. Bez Raggera (fake / brak HTTP) działa lokalny stub w procesie.

- Lista: `GET` → `200 {"group_id":"simplybot","documents":[{"doc_id","filename","title","status","job_id", "version"?}],"upload":{"formats":["pdf"],"max_bytes":26214400}}` (`formats` zawiera `docx` po `BOT_CORE_GROUP_DOCS_DOCX_ENABLED=true`).
- Upload: `POST` multipart pole `file` (PDF; DOCX tylko przy fladze, walidacja rozszerzenia, MIME i sygnatury `PK`) → `202` z tą samą listą pozycji (zwykle
  `status: queued` + `job_id`). Błędy: `422 not_pdf` (tryb tylko PDF) / `422 unsupported_type` (zły DOCX lub typ przy włączonym DOCX), `413 too_large`, `403 forbidden`
  (Ragger 401/403, w tym `target_forbidden`), `422 upload_rejected`,
  `502 ragger_unavailable` (sieć/timeout/5xx, bez retry), `502 wrong_group` (po uploadzie
  dokument nie jest w `simplybot` albo klucz czatu go nie widzi).
- Job: `GET /v1/group-documents/jobs/{job_id}` →
  `{"job_id","doc_id","status","chunks_count","error_code"}`.
- Usunięcie: `DELETE /v1/group-documents/{doc_id}?group_id=` → `204` (właściciel grupy lub admin,
  CSRF). Dokument jest odpinany **tylko od tej grupy** (`DELETE /v1/documents/{id}/groups/{group}`
  w Raggerze) i zostaje w pozostałych. Gdy to jego jedyna grupa, trafia do kosza Raggera (bez
  `purge`, 30 dni). Odmowy: `403`, `404`, `409 last_group` (wyścig: grupa stała się ostatnia —
  ponów, UI pokaże ostrzeżenie o koszu), `409 document_not_ready` (trwa indeksowanie), `409 document_in_trash`, `429` z `Retry-After`.
  - Analizy „Analizuj i reindeksuj” (D-157): `GET /v1/group-documents/{doc_id}/analysis?group_id=`
    → `{"sessions":[{"session_id","scope":"document|group","state","shared"}],"last_group":bool}`
    (aktywne oraz opublikowane obejmujące dokument; `last_group` = usunięcie przeniesie dokument
    do kosza; uprawnienia jak przy usuwaniu).
  - Zgoda w `DELETE`: powtarzane `discard=<session_id>:active|published`. Sesja bez zgody lub
    w innym stanie → `409 analysis_active`, nic się nie zmienia. Aktywne są usuwane, opublikowane
    wycofywane, potem dokument jest odpinany od grupy (albo trafia do kosza). Ragger przy odpięciu
    nie rusza sesji analizy, więc bot-core robi to sam — tylko dla sesji tej grupy, za zgodą.
    Błędy: `analysis_removal_failed` (nic nie usunięto),
    `analysis_cancelled_document_kept`, `publication_rolled_back_document_kept`.
- Fragmenty: `GET /v1/group-documents/{doc_id}/chunks?group_id=&offset=0&limit=20` (`limit` ≤ 200) →
  `200 {"doc_id","items":[{"chunk_id","text","kind":"text|table","page","page_end","section"}],"next_offset"}`.
  Dostęp jak do listy, a dodatkowo dokument musi należeć do wskazanej grupy. Błędy:
  `404 group_not_found|document_not_found`, `403 forbidden`, `409 document_not_ready|document_in_trash`,
  `503 index_unavailable`, `502 ragger_unavailable`.

## `GET /v1/admin/conversations` i `GET /v1/admin/conversations/{conversation_id}`

Podgląd rozmów dla admina (CORE-12, D-59). Tylko **admin** (`403` dla `user`, `401` bez sesji).
**Status: na `main` (#20).** UI dopasowane w #23.

- Lista: `200 {"conversations": [{"conversation_id", "channel", "created_at", "escalated", "summary"}]}`, najnowsze pierwsze. Opcjonalnie `?channel=text|voice` — filtr kanału (`422` przy innej wartości).
- Szczegóły: `200 {"conversation_id", "channel", "created_at", "ended", "escalated", "escalation_reason"?, "turns": [{"role", "text", "intent"?, "citations"?, "ragger_response"?}], "trace_id", "langfuse_url"?}`; `404` nieznana rozmowa. `trace_id` = `conversation_id`; `langfuse_url` tylko gdy skonfigurowane `LANGFUSE_*` i jest choć jedna tura: prowadzi do trace'a ostatniej tury (`trace_id` w Langfuse = jej `request_id`; pozostałe w sesji `conversation_id`) (UI: link „Otwórz w Langfuse”). `ragger_response` — surowa odpowiedź KnowledgeClient/Raggera na turę wiedzową (G4/#157), tylko w adminie.
- Rozmowy są trwałe w SQLite (`BOT_CORE_CONVERSATIONS_DB_PATH`); restart bot-core
  zachowuje listę, tury, Debug i nagranie. Transkrypt jest zapisany po redakcji PII.
  Bot-core działa z jednym workerem; cache rozmów nie synchronizuje równoległych procesów.

## `PUT /v1/conversations/{conversation_id}/turn-latency`

Czasy TTS z bramki głosowej (D-142). Właściciel rozmowy, kanał `voice`, w deployu token serwisowy
(VA-10). Body: `{"request_id", "tts_ms"?, "tts_first_sentence_ms"?, "tts_first_audio_ms"?}`
(0–600000 ms, inne pola → `422`). `204`; `404` gdy nie ma tury o tym `request_id`; `409` dla czatu.

## `GET /v1/admin/conversations/{conversation_id}/debug`

Ślad Debug per tura (D-105 / CORE-18). Tylko **admin** (`403` dla `user`, `401` bez sesji). `404` nieznana rozmowa.

- `200 {"conversation_id", "channel", "created_at", "product_id", "profile_id", "turns": [{"index", "user_text", "bot_text", "intent", "debug", "latency_ms"?}]}`
- `debug` (lub `null`): `prompts` (kind/version/prompt_id/text/profile_id), `classifier` (input + output), `ragger` (request z endpoint/query/groups/top_k/headers bez sekretów, response z hits/status/`stages` (`timings_ms` z `gemini_decisions` zamiast aliasu `drex`, `gemini_decisions_rejected`; D-124, D-126)/raw, latency_ms, timeout, budget_exceeded, error; awarie transportu: `timeout`, `http_5xx`, `http_401`, `http_403`), `bank_actions` (tool/phase/ok/error_code — bez body), `outcome` (reason/final_text/intent), `dialog_state`, `turn_total_ms`, `timing` (`stages` — czas każdego etapu w ms: `classify`, `rewrite`, `ragger`, `answer_llm`; `llm` — per etap `total_ms`, `ttft_ms` (`null` bez streamingu), `output_tokens`, `tokens_per_s` (D-142), dla `answer_llm` także `llm_request_ms` od początku tury (D-160); `stages` ma też płaskie metryki `answer_ttft_ms` (od początku tury) i `rewrite_ttft_ms` (od wysłania przepisania), `null` przy błędzie lub braku wywołania (D-162); w kanale głosowym `stages` ma też `tts_ms`, `tts_first_sentence_ms`, `tts_first_audio_ms`; `turn_limit_ms`; `timeout_stage`). Przekroczenie limitu tury daje powód `technical:timeout:<etap>` (UI: sekcja „Czasy etapów”). `classifier.output` pochodzi z modelu decyzyjnego (D-132); `model_failure` (`timeout`/`error`/`null`) to awaria modelu, `low_confidence` to pewność poniżej progu (D-133); `slots` to lokalne sygnały z wypowiedzi.
- Retencja = rozmowa (OPS-02 / D-108); PII jak w CORE-12; klucze API zawsze `***`; bez wysyłki na zewnątrz.

**Cytaty (SB-CITATION-MIGRATION):** `locator` to etykieta do wyświetlania (Ragger `source.label`, nie parsować). Pola strukturalne (`chunk_id`, `page`, `page_end`, `section`, `content_hash` = SHA-256 treści fragmentu jako wersja cytowanego tekstu, `url`) pojawiają się tylko, gdy Ragger je zwrócił (RG-CITATION-SCHEMA); starsza odpowiedź daje wyłącznie trzy stare klucze. Dotyczy SSE `final`, podglądu admina i eksportu RODO.

## Logi (tylko admin, D-130)

- `GET /v1/admin/logs/{service}` — `service`: `bot-core`, `voice-gateway`, `mock-bank`, `ragger`.
  Parametry: `level` (minimalny), `q`, `conversation_id`, `request_id`, `limit` (1–500, domyślnie
  200). Odpowiedź: `{service, status, detail, items}`; `status`: `ok`, `not_configured`,
  `forbidden`, `unavailable`.
- `GET /v1/admin/logs/{service}/stream` — SSE: `status` (przy zmianie), `logs` (`{items}` tylko
  nowe), `end` (po 5 minutach: połącz ponownie). Kończy się też po utracie sesji admina.
- Użytkownik bez roli admin: `403`; bez sesji: `401`. Każda odpowiedź HTTP ma `X-Request-Id`.

## Retencja i RODO (OPS-02)

Tylko **admin**. Szczegóły: `docs/ops-rodo-retention.md`.

- `DELETE /v1/admin/conversations/{conversation_id}` → `204` (kaskada: nagranie, Debug, eskalacja, flow); `404` nieznana.
- `POST /v1/admin/retention/purge` → `200` ze statystykami usunięć wg
  `BOT_CORE_CONVERSATION_RETENTION_DAYS` / `BOT_CORE_RETENTION_RECORDING_DAYS`.
- `GET /v1/admin/accounts/{account_id}/data-export` → rozmowy **tylko** tego konta (+ eskalacje tych id); `404` nieznane konto.
- `DELETE /v1/admin/accounts/{account_id}/conversations` → `200 {"ok", "deleted_conversation_ids"}`.

## `POST /v1/conversations/{conversation_id}/turns`

Body: `{"text": string 1…2000 znaków (po przycięciu spacji), "asr_confidence"?: 0…1}`.

Błędy przed strumieniem: `404` nieznana rozmowa, `409` rozmowa zakończona,
`422` niepoprawne body.

Odpowiedź `200 text/event-stream`, zdarzenia w kolejności (nieznane zdarzenia klient pomija). `sentence` zastępuje szkic z `delta`; `final` jest ostateczny i też go unieważnia:

| Zdarzenie | Ile | `data` (JSON) |
|---|---|---|
| `filler` | 0–1, przed zdaniami | `{"text": "Chwileczkę, sprawdzam."}` — gdy odpowiedź nie jest gotowa po `BOT_CORE_FILLER_AFTER_S` |
| `delta` | 0…n, tylko kanał `text` | `{"text": "..."}` — przyrost zdania w budowie (D-165); klient dokleja go do szkicu. Przed potwierdzeniem przez `sentence` |
| `retract` | 0…n, tylko kanał `text` | `{}` — usuń szkic (przyrosty od ostatniego `sentence`): zdanie nie przeszło strażnika albo strumień się urwał (D-165) |
| `sentence` | ≥ 1 | `{"text": "..."}` — jedno zdanie, bez markdown, gotowe do TTS; przypisanie źródła na początku odpowiedzi z wiedzy dodaje model wg promptu systemowego (D-129) |
| `final` | dokładnie 1, ostatnie | `{"intent", "intents": [string], "confidence": number, "clarification_needed": boolean, "route", "citations": [{"doc_id", "title", "locator", "chunk_id"?, "page"?, "page_end"?, "section"?, "content_hash"?, "url"?}], "end_conversation", "escalation_reason", "product_id": string\|null}` (+ `ragger_response`, `knowledge_answer` i `latency_ms` gdy dotyczy) |

- `route`: `knowledge` | `meta` | `action` | `escalation`. Tylko `knowledge`
  wyszukuje dokumenty (domyślnie Ragger `POST /v1/simplybot/search`, D-146; grupa rozmowy, domyślnie `simplybot`).
  Akcje obsługuje FlowEngine; eskalacja zwraca powód.
- Domyślnie LLM zwraca etykiety P0 z `docs/intents.md`; jawny tryb
  `BOT_CORE_CLASSIFIER_BACKEND=stub` zachowuje offline z `unclassified`.
- `intents` zawiera wszystkie rozpoznane etykiety bez priorytetów (D-90).
  Przy wielu intencjach lub pewności poniżej progu `intent=unclear`, `route=meta`,
  `clarification_needed=true`; bot dopytuje i nie wyszukuje ani nie wykonuje akcji.
  `thanks` + `goodbye` nie kończy rozmowy automatycznie.
- `confidence` to samoocena modelu [0,1], nie skalibrowane prawdopodobieństwo;
  próg domyślny 0.75 (`BOT_CORE_CLASSIFIER_THRESHOLD`). Sloty/search_query są
  wewnętrznym wynikiem klasyfikacji, bez dodawania danych osobowych do SSE.
- Wyszukiwanie (D-136): każde wyszukiwanie (`POST /v1/simplybot/search`) niesie `pipeline.decision_threshold=0.55`
  (stała `DECISION_THRESHOLD`, bez ustawienia w UI); wymaga Raggera z kontraktem ≥ 3.1.0.
  Odpowiadający odpowiada z dokumentów, które przeszły filtr; przy częściowym pokryciu nazywa brak,
  odmawia tylko, gdy żaden dokument nie dotyczy pytania. Debug: `ragger.request.decision_threshold`,
  `ragger.response.decision` (`status`: `verified` / `skipped` / `unverified` / `no_documents`,
  `documents_passed`, `documents_unverified`) i `p_yes` przy trafieniach (`null` = niezweryfikowane).
- Odpowiedź wiedzy (CORE-08 + F2/F4): `answer_rules` w prompcie; kwoty/liczby tylko
  z **cytowanych** fragmentów; model może zwrócić dopytanie
  (`needs_clarification` → UI F5: clarification, nie „brak źródeł”).
- Nieoczekiwany błąd w turze → przeprosiny bez kodu błędu („nie mogę teraz wykonać tego polecenia… konsultant”, D-148; kod tylko w Debug) i `final` (strumień nigdy nie urywa się bez `final`).
  Gdy zawiedzie sama klasyfikacja, `final` ma `intent: "unclassified"` i `route: "meta"` (bez wiedzy i akcji).
- Brak dowodów → zdania „Nie mam tej informacji…” + propozycja konsultanta, `citations: []`.
- Wolna klasyfikacja lub wiedza → `filler`; timeout klasyfikacji 8 s. Limit tury / wiedzy zależy od kanału (D-115):
  głos 30 s / 15 s, czat 45 s / 30 s. Po przekroczeniu: „Nie udało mi się teraz znaleźć odpowiedzi…”
  (`failure_reason: timeout`). Brak klucza/awaria → komunikat techniczny.
- `end_conversation: true` po pożegnaniu; kolejne tury → `409`. D-167: podziękowanie i pożegnanie („dzięki”, „nie, dziękuję”, „to wszystko”) rozpoznaje bot-core przed klasyfikatorem i Raggerem (gdy nie trwa dopytanie); `goodbye` kończy rozmowę, a samo podziękowanie tylko w kanale `voice`.
- Propozycja bota z końca odpowiedzi z wiedzy (`pending_offer`, D-166) jest ważna w następnej turze; „Tak” / „Tak, mam Konto X” to zgoda, „Nie. <pytanie>” odrzuca propozycję i zadaje nowe pytanie. Stan nie jest częścią SSE.
- `delta` i `retract` dostaje tylko kanał `text`; kanał `voice` (gateway) widzi `sentence`, `filler` i `final`.

Przykład:

```bash
cid=$(curl -s -X POST 127.0.0.1:8080/v1/conversations \
  -H 'content-type: application/json' -d '{"channel":"text"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["conversation_id"])')
curl -N -X POST 127.0.0.1:8080/v1/conversations/$cid/turns \
  -H 'content-type: application/json' -d '{"text":"Ile kosztuje wypłata z bankomatu za granicą?"}'
```
