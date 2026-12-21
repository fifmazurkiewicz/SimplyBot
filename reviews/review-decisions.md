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
