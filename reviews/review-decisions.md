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
