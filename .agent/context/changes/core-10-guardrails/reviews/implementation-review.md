# Implementation review — core-10-guardrails

**Niezależność:** drugie przejście w tej samej sesji, NIE niezależny recenzent (disclosure wg AGENTS.md).

| ID | Ustalenie | Decyzja |
|---|---|---|
| REV-01 | „Czy warto kupić kartę/konto oszczędnościowe?” było wykrywane jako porada inwestycyjna | Fix now: zawężono obiekty inwestycyjne; testy `test_legitimate_questions_are_not_blocked` |
| REV-02 | Guardrails przed aktywnym flow: „pogoda” w trakcie zgody nie przerywa flow | Accept: stan flow bez zmian, zamierzone (brak akcji) |
| REV-03 | Pola `extra` logów nie są redagowane | Accept: kod nie loguje w nich treści; zapisane w evidence |
| REV-04 | Heurystyka bez parafraz | Accept: siatka bezpieczeństwa; narzędzia startuje tylko router po klasyfikacji; pomiar CORE-02 |
