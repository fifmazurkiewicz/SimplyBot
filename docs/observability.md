# Podgląd awarii bez treści rozmów (SB-observability-f3)

Zasada (D-119): **brak zewnętrznego monitoringu błędów** (Sentry usunięty). Awarie widać w trzech
miejscach: lokalny log procesu (po redakcji PII, `logging_redaction`), zakładka Debug (D-105,
ślad tury) oraz opcjonalnie Langfuse (EVAL-04; pełna treść, D-131 — sekcja niżej). Ten dokument ustala,
**co wolno** zapisać w logu lub zdarzeniu diagnostycznym, żeby awarię dało się zbadać bez treści
rozmów (RODO: minimalizacja, patrz `ops-rodo-retention.md`).

## Konsola logów admina (D-130)

Widok **Logi** (tylko rola `admin`, API zwraca innym 403): zakładki Bot-core, Voice gateway,
Mock bank i Ragger. Na żywo przez SSE, filtry poziom/tekst/rozmowa/żądanie, szczegóły JSON i
przejście do tury w Debug. Diagram: [`architecture/log-console.html`](architecture/log-console.html).

- Każda z trzech usług trzyma ostatnie 2000 wpisów **w pamięci** (restart je czyści) i pisze te
  same linie JSON na stderr (`libs/logbuffer`): `ts`, `level`, `logger`, `msg`, `request_id`,
  `conversation_id`, `turn_id`, `route`, `status`, `duration_ms`, `details`.
- `GET /internal/logs` w bramce wymaga `X-Gateway-Token` (bez tokenu tylko loopback, nigdy z
  przeglądarki), w mock-banku `Authorization: Bearer MOCK_BANK_TOKEN`.
- Logi Raggera: `GET /v1/admin/logs` kluczem `RAGGER_API_KEY` ze scope `logs`; 401/403/404 to
  „brak uprawnienia logs w kluczu Raggera”. Kontrakt nie jest jeszcze przypięty (czeka na PR
  Raggera), więc bot-core czyta tolerancyjnie, filtruje także u siebie i odpytuje co 2 s.
- Korelacja: bot-core wysyła `X-Request-Id` i `X-Conversation-Id` do Raggera i mock-banku,
  bramka daje każdej turze nowy `X-Request-Id`. `turn_id` = indeks tury w Debug.
- Sekrety (klucze, tokeny, ciasteczka, skonfigurowane `SecretStr`) są maskowane przed zapisem.
- Strumień na żywo nie przedłuża sesji admina; robi to zmiana zakładki lub filtrów. Po limicie
  bezczynności otwarta zakładka kończy się wylogowaniem.
- Odpowiedzi 401 nie trafiają do bufora. Inne anonimowe żądania (np. 404) nadal są logowane.

## Ślady w Langfuse (D-131)

Decyzja właściciela z 2026-12-22: aplikacje nie są produkcyjne, RODO ich nie dotyczy, więc do
Langfuse idzie **pełna treść** (pytania, odpowiedzi, prompty, wyniki Raggera). Sekrety (klucze,
tokeny, ciasteczka, skonfigurowane `SecretStr`) są maskowane. Bez obu kluczy `LANGFUSE_*` nic
nie jest wysyłane. **Przed użyciem produkcyjnym tę decyzję trzeba cofnąć.**
Diagram: [`architecture/langfuse-tracing.html`](architecture/langfuse-tracing.html).

- Wysyłka: OTLP/HTTP JSON na `{LANGFUSE_HOST}/api/public/otel/v1/traces` w wątku w tle; błąd
  lub pełna kolejka nie zatrzymują rozmowy. Oceny symulatora: `/api/public/scores` z `sessionId`.
- Trace na turę (czat i głos): `turn` → `classify` (z `classify_decision`, `classify_llm`),
  `rewrite` (`rewrite_llm`), `ragger_search`, `answer_llm`, `tool:*` (mock-bank), `stt`/`tts`.
  Wywołania LLM mają model, tokeny i koszt.
- Metadane generacji: `total_ms`, `ttft_ms`, `output_tokens`, `tokens_per_s` (D-142). Te same liczby
  są w Debug (`timing.llm`, klucze jak w `timing.stages`). Odpowiedź i przepisanie idą z
  `stream: true` wyłącznie po to, żeby zmierzyć TTFT: strumień jest składany w całość przed
  walidacją, a limit czasu obejmuje cały strumień. Model decyzyjny nie ma streamingu, więc jego
  `ttft_ms` to `null`. `tokens_per_s` = tokeny wyjścia / czas całkowity wywołania.
  Uwaga (pomiar sprzed D-143; odpowiedź idzie dziś jako `json_schema`, tool call wymusza
  przepisanie): przy wymuszonym tool callu dostawca może wysłać jego argumenty w jednym
  kawałku — wtedy TTFT jest bliski czasowi całkowitemu i to nie jest błąd pomiaru.
  Potwierdzone na żywo (2026-12-25, Google AI Studio, 4 wywołania odpowiedzi i 4 przepisania):
  argumenty przychodzą jednym kawałkiem, więc dziś TTFT ≈ czas całkowity.
- D-160: generacja `answer_llm` ma też `llm_request_ms` — czas od początku tury do wysłania
  zapytania do modelu odpowiedzi. `llm_request_ms + ttft_ms` = pierwszy token w turze. `ttft_ms`
  to pierwszy token strukturalnej odpowiedzi, `first_sentence_ms` — pierwsze gotowe zdanie, `first_delta_ms` (D-165, czat) — pierwszy przyrost tekstu wysłany do UI.
- D-162: płaskie metryki tury `answer_ttft_ms` (= `llm_request_ms + ttft_ms` modelu odpowiedzi,
  od początku tury w bot-core) i `rewrite_ttft_ms` (od wysłania zapytania przepisania). Są w
  `timing.stages` (osobne wiersze w Debug), w logu `turn latency` (`latency_ms`) i w Langfuse:
  metadane spanu `turn` oraz liczbowe score'y o tych samych nazwach, przypięte do trace'a (do
  filtrowania i agregacji). Klasyfikator nie ma streamingu, więc nie ma takiego pola. Błąd,
  timeout lub brak wywołania = `null` w `timing.stages` i logu; w Langfuse pole i score są
  pomijane. Gdy model odpowiedział, a odpowiedź odrzuciła walidacja, TTFT zostaje. To metryki,
  nie etapy: nie sumować ich z czasami etapów.
- Czasy TTS przychodzą po turze i tworzą w jej trace'ie span `tts` (`tts_first_sentence_ms`,
  `tts_first_audio_ms`, `tts_ms`).
- `trace_id` i `metadata.request_id` = `X-Request-Id` tury (ten sam dostaje Ragger, więc po nim
  łączy się ślady obu aplikacji i wpisy w Logach); `session_id` = `conversation_id`,
  `user_id` = konto; tagi `channel:*`, `voice_mode:*`, `doc_group:*`.
- Do Raggera idą `X-Request-Id`, `X-Conversation-Id`, `X-Session-Id` (= rozmowa) i `X-User-Id`
  (= konto), więc sesje obu aplikacji się łączą.
- Sekrety z rozmowy (PIN, CVV, hasło, numer karty lub rachunku, także dyktowane słowami) są
  maskowane; wypowiedź z dyktowanym sekretem jest ukrywana w całości. To wzorce, nie gwarancja.
- Tura przerwana (rozłączenie, błąd) też wychodzi, z poziomem ERROR.
- `stt`/`tts` to tylko czasy przysłane przez klienta głosowego (`client_latency_ms`), bez audio;
  czas TTS bieżącej tury nie jest znany w chwili wysyłki. W Gemini Live wypowiedzi z
  `/transcript` idą jako osobne, jednospanowe trace'y `stt` (użytkownik) i `tts` (bot).
- Reguły allowlisty poniżej dotyczą **logów**, nie Langfuse.

## Dozwolone metadane (allowlista)

| Klucz / pole | Po co | Gdzie |
|---|---|---|
| `stage` | etap, w którym wystąpił błąd (`classify`, `ragger_search`, `guardrail`, `turn`, …) | bot-core |
| `failure_reason`, `guardrail` | krótki kod powodu (`timeout`, `provider_error`, rodzaj guardrailu), nigdy komunikat dostawcy | bot-core |
| `latency_ms` (etapy: classify, ragger, llm, tts, razem) | opóźnienia i przekroczenia budżetów | bot-core, bramka głosowa |
| `intent`, `kind`, `status`, `duration_ms` | intencja, trasa tury, wynik i czas etapu lub żądania HTTP | wszędzie |
| `conversation_id` | nieprzezroczysty identyfikator do powiązania z Debug | bot-core, bramka |
| `account_id`, `role`, `by`, `login_present` | audyt zarządzania kontami (bez loginu i hasła) | bot-core (konta) |
| kod HTTP, nazwa klasy wyjątku, nazwa dostawcy, id modelu | diagnoza integracji | wszędzie |
| liczniki (próby, rozmiar w bajtach, czas trwania) | limity i koszty | wszędzie |

## Zabronione w logach i zdarzeniach

Treść wypowiedzi i odpowiedzi, transkrypty, audio, zapytania do Raggera, fragmenty dokumentów,
prompty, ciała żądań i odpowiedzi dostawców, nagłówki z kluczami/ciasteczkami, hasła, PIN, PAN,
NRB, PESEL, adresy e-mail, bezwzględne ścieżki plików użytkownika, zmienne lokalne i zrzuty stosu
z wartościami. Komunikat wyjątku dostawcy też odpada (może zawierać fragment danych): zapisujemy
klasę i kod powodu.

## Decyzje dla bramki głosowej i interfejsu

- **Bramka głosowa (`voice/gateway`):** tylko **lokalne logi** na stdout z powyższej allowlisty
  (`reason`, `status`, `latency_ms`, `conversation_id`). Brak SDK i wysyłki na zewnątrz; logi
  transportu WebSocket i STT są wyciszone (`_NoTransportDebug`, cichy logger STT).
- **Interfejs (`ui/`):** **bez telemetrii** — brak `console.*` w kodzie produkcyjnym, brak SDK
  monitoringu i wywołań do zewnętrznych usług poza API bota/bramki i (tryb Gemini Live, świadomy
  wybór użytkownika) Google. Błąd użytkownik widzi jako komunikat; szczegóły są w Debug bot-core.
- **Przywrócenie zewnętrznego monitoringu** wymaga nowej decyzji właściciela (D-119) oraz
  weryfikacji wysyłanego zdarzenia na danych syntetycznych.

## Egzekwowanie

`services/bot-core/tests/test_observability_allowlist.py` skanuje kod źródłowy: klucze `extra=`
w logach bot-core, mock-banku i bramki muszą należeć do allowlisty (nowy klucz wymaga świadomej
zmiany testu i tego dokumentu), a UI nie może zawierać `console.*` ani SDK monitoringu.
