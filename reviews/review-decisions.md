# Review decisions

## RD-2026-12-13-01 — Stawka musi dotyczyć tego samego wiersza co czynność

- Finding: P1 z implementation review dla `fix/knowledge-miss-product-scope`.
- Decision: **Fix**.
- Rationale: kwota z innej pozycji produktu (np. „Prowadzenie konta 0 zł”) nie
  jest dowodem stawki przelewu zagranicznego i nie może wyprzeć ogólnego TOiP.
- Resolution: `_has_fee_evidence` wiąże wzorce czynności i stawkę w obrębie
  jednego wiersza/zdania; regresja obejmuje niezwiązaną opłatę w tym samym
  fragmencie produktu. Rozpoznawane wartości obejmują `zł`, `PLN`, `%` i
  warianty bezpłatności.
- Re-evaluation trigger: zmiana formatu fragmentów tabelarycznych zwracanych
  przez Ragger albo wykrycie poprawnej stawki rozbitej między rekordami.

## 2026-12-22 — PR #275 (konsola logów), przegląd świeżego agenta

### LOG-1 — otwarta zakładka Logi omija limit bezczynności admina

- Severity: medium. Disposition: **Fix**.
- Resolution: strumień sprawdza sesję bez jej przedłużania; aktywność to zmiana zakładki lub
  filtrów. Regresja: `test_live_stream_does_not_keep_an_idle_admin_session_alive`.

### LOG-2 — obcięty traceback gubi błąd, a wpis nie ma `request_id`

- Severity: medium. Disposition: **Fix**.
- Resolution: zostaje ogon tracebacku; middleware loguje wyjątek w kontekście żądania.

### LOG-3 — anonimowe żądania zalewają bufor i mogą podać cudzy identyfikator

- Severity: low. Disposition: **Fix** dla 401 (nie trafiają do bufora).
- Otwarte: inne anonimowe żądania (np. 404) z nagłówkami korelacji nadal są logowane.
  Potrzebna decyzja właściciela (akceptacja albo dalsze zawężenie); ponowna ocena przed
  wystawieniem aplikacji poza sieć lokalną.

## 2026-12-22 — PR #276 (ślady Langfuse), przegląd świeżego agenta

- LF-1 (high) PIN, hasło i numer karty szły do Langfuse jawnie. **Fix**: `mask_secrets` na całej
  treści, wypowiedź z sekretem ukryta; test `test_dictated_secrets_never_reach_langfuse`.
- LF-2 (medium) Tury przerwane nie były wysyłane. **Fix**: `abort_turn` w `finally`.
- LF-3 (medium) Przy limicie czasu ginęły spany LLM. **Fix**: span rejestrowany od startu.
- LF-4 (low) Gemini Live: `/transcript` to osobne trace'y obok tury `/ask`. **Otwarte**, decyzja
  właściciela (łączy je sesja rozmowy); ponowna ocena, gdy będą potrzebne metryki per tura głosu.
- LF-5 (low) Kolejka ginęła przy restarcie. **Fix**: `shutdown` z limitem 3 s w lifespan.

## 2026-12-22 — SB-voice-settings-ux, drugie przejście autora (nie jest to przegląd niezależny)

- VS-1 (medium) 401 z ElevenLabs (nasz klucz bez prawa odczytu głosów) był zgłaszany jako brak
  dostępu do głosu i blokował zapis oraz rozmowę. **Fix**: 401 → `voice_check_unavailable`.
- VS-2 (medium) Limit sprawdzeń obejmował tylko HTTP, a `start` przez WebSocket pytał ElevenLabs bez
  limitu. **Fix**: limit w `VoiceCatalog.check`;
  test `test_call_start_counts_against_the_same_check_limit`.

## 2026-12-23 — SB-groups-ux, przegląd świeżego agenta

- GU-1 (medium) Równoległe usuwanie członków przywracało na liście już usuniętą osobę. **Fix**: jedna
  operacja na członkach naraz; test „drugie usunięcie członka czeka”.
- GU-2 (low) Fokus klawiatury ginął po „Pokaż więcej fragmentów”. **Fix**: fokus na pierwszy nowy
  fragment (`DocumentChunks.test.tsx`).
- GU-3 (low) Wspólny stan `busy` pokazywał fałszywe „Usuwanie…”, a „Anuluj” działało w trakcie
  kasowania. **Fix**: osobny stan `deleting`, anulowanie zablokowane w trakcie.

## 2026-12-25 — porównanie oryginał/zmiana (D-155), drugi przebieg autora (nie jest niezależny)

### ARD-1 — bardzo długi tekst: „zmieniona” bez podświetlenia i bez wyjaśnienia

- Severity: low. Disposition: **Fix**.
- Resolution: komunikat nad kolumnami; test w `AnalyzeReindexView.test.tsx`.

## 2026-12-25 — usuń/od nowa i „Akceptuj wszystkie”, drugi przebieg autora (nie jest niezależny)

### ARR-1 — otwarty dialog „akceptuj oflagowane” przeżywał usunięcie i nową analizę

- Severity: medium. Disposition: **Fix**.
- Resolution: dialog jest zamykany przy każdej zmianie sesji (`transition`).

### ARR-2 — atrapa: anulowana sesja „ożywała” w strumieniu zdarzeń

- Severity: low (tylko testy). Disposition: **Fix**.
- Resolution: `DELETE` czyści zaplanowane kroki atrapy.
