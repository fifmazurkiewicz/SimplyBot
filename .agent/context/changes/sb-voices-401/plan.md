# Plan

## Scenariusze ryzyka

| ID | Scenariusz użytkownika / biznesu | Wpływ | Prawd. | Głębokość | Źródło |
|---|---|---|---|---|---|
| V401-1 | Niedostępna lista głosów wylogowuje zalogowanego użytkownika | wysoki | wysokie (odtworzony błąd) | Vitest zachowania + E2E 360 px | zgłoszenie P2, R-13 |
| V401-2 | Niedostępna lista blokuje wybór/zapis głosu zamiast dać fallback | średni | wysokie (ten sam błąd) | Vitest 401/403/502 i obserwowalny formularz | zgłoszenie P2 |
| RAG20-1 | Stary model pól debug rozjeżdża konsumenta z Raggerem 2.0.0 | średni | wysokie (opublikowana zmiana) | guard kontraktu + pytest normalizacji | Ragger 2.0.0, R-13 |
| AUTH-1 | Złagodzenie obsługi 401 ukrywa prawdziwe wygaśnięcie sesji bot-core | wysoki | średnie | istniejące + ukierunkowane testy 401 bot-core | polityka auth, R-08 |

Mapa `docs/testing-strategy.md` jest szkicem, więc oceny nie obniżają głębokości.

## Kroki

1. Dodać czerwone testy Vitest i Playwright dla `401` gatewaya oraz zachowania
   fallbacku; potwierdzić, że autorytatywny `401` bot-core nadal wygasza sesję.
2. Zmienić obsługę błędu listy głosów bez wpływu na pozostałe endpointy.
3. Przypiąć kontrakt 2.0.0 z Ragger `main`, usunąć kompatybilność `drex*` i
   zaktualizować testy kontraktu/debug.
4. Uruchomić guard kontraktu, ukierunkowane testy, następnie pełne ruff, mypy,
   pytest, Biome i Vitest oraz E2E na własnych portach.
5. Wykonać implementation-review, poprawić ustalenia, commit, push i PR do main.

