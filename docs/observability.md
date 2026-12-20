# Podgląd awarii bez treści rozmów (SB-observability-f3)

Zasada (D-119): **brak zewnętrznego monitoringu błędów** (Sentry usunięty). Awarie widać w trzech
miejscach: lokalny log procesu (po redakcji PII, `logging_redaction`), zakładka Debug (D-105,
ślad tury) oraz opcjonalnie Langfuse (EVAL-04, tylko zredagowane dane). Ten dokument ustala,
**co wolno** zapisać w logu lub zdarzeniu diagnostycznym, żeby awarię dało się zbadać bez treści
rozmów (RODO: minimalizacja, patrz `ops-rodo-retention.md`).

## Dozwolone metadane (allowlista)

| Klucz / pole | Po co | Gdzie |
|---|---|---|
| `stage` | etap, w którym wystąpił błąd (`classify`, `ragger_search`, `guardrail`, `turn`, …) | bot-core |
| `failure_reason`, `guardrail` | krótki kod powodu (`timeout`, `provider_error`, rodzaj guardrailu), nigdy komunikat dostawcy | bot-core |
| `latency_ms` (etapy: classify, ragger, llm, tts, razem) | opóźnienia i przekroczenia budżetów | bot-core, bramka głosowa |
| `conversation_id` | nieprzezroczysty identyfikator do powiązania z Debug | bot-core, bramka |
| `account_id`, `role`, `by`, `login_present` | audyt zarządzania kontami (bez loginu i hasła) | bot-core (konta) |
| `llm_intent`, `drex_intent`, `*_confidence`, `drex_status` | porównanie klasyfikatorów (etykiety, nie wypowiedzi) | bot-core |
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
