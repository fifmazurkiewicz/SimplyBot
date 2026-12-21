# Implementation review

## Zakres

- Baza/merge-base: `a1ce1be06dd2751541df3763a6c2313721237dbf` (`origin/main`).
- Przejrzano pełny diff zmiany, kontrakt, ścieżki wywołań i dowody testowe.
- Review wykonano jako jawny drugi pass tej samej sesji; nie był niezależny,
  ponieważ reguły sesji nie pozwalają uruchomić subagenta bez prośby użytkownika.

## Ustalenia

- REV-01 (medium, naprawione przed zatwierdzeniem): brakowało testu, że `401` z
  bot-core nadal wygasza sesję. Dodano `SB-voices-401: 401 z bot-core nadal wygasza sesję`.
- Brak otwartych ustaleń wymagających dyspozycji.

## Pokrycie planu

- 401/403/502 gatewaya: Vitest + Playwright 360 px.
- Fallback: profil pozostaje w selekcie, ręczne ID jest dostępne i zapisywalne.
- Bot-core 401: osobny Vitest potwierdza callback wygaśnięcia sesji.
- Kontrakt: wierna kopia 2.0.0 + guard braku usuniętych pól.
- Pozostałości obsługi aliasów: usunięte z bot-core/UI i testów debug.

## Bezpieczeństwo i prywatność

- Granica auth jest węższa: pomocniczy gateway nie może wylogować sesji bot-core.
- Brak nowych danych, logowania treści, sekretów, zależności lub telemetrii.

## Konwencje i weryfikacja

- Ruff, format, mypy, pytest, Biome, Vitest, build UI oraz E2E przeszły;
  szczegóły w `../evidence.md`.
- Kontrakt jest identyczny z lokalnym `Ragger/main` przy `6db1ddd`.

## Wynik

**APPROVE.** Kryteria akceptacji mają dowody, brak nierozwiązanych blockerów.
