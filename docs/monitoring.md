# Monitoring błędów (Sentry, SH-09)

Zasady: `AGENTS.md` (Sentry), D-83 (Sentry dostaje tylko metadane techniczne). Kod:
`services/*/src/*/monitoring.py` (dwie identyczne kopie, brak wspólnej biblioteki).

## Mapowanie

| Serwis | Projekt Sentry (do założenia) | Zmienne | Środowisko |
|---|---|---|---|
| bot-core | `simplybot-bot-core` | `BOT_CORE_SENTRY_DSN`, `BOT_CORE_SENTRY_RELEASE` | `BOT_CORE_ENVIRONMENT` |
| mock-bank | `simplybot-mock-bank` | `MOCK_BANK_SENTRY_DSN`, `MOCK_BANK_SENTRY_RELEASE` | `MOCK_BANK_ENVIRONMENT` |

Pusty DSN = Sentry wyłączony (domyślnie, także w CI i lokalnie). Wydanie: SHA commita.

## Co wychodzi

Zdarzenie jest budowane od zera z allowlisty (`_scrub`): typ i moduł wyjątku, ramki
(moduł, funkcja, linia), tagi `service` i `stage`, środowisko, wydanie, czas, poziom.
Nie wychodzą: treść wyjątku, zmienne lokalne, kod źródłowy, ścieżki bezwzględne,
nagłówki, URL i zapytanie, ciała żądań, breadcrumbs, wypowiedzi, transkrypty, dane
persony, użytkownik. Wyłączone: replay, profilowanie, tracing, sesje, logi, integracje
automatyczne. Awaria monitoringu nie psuje aplikacji.

## Co jest zgłaszane

- nieobsłużone wyjątki w FastAPI obu serwisów (integracja Starlette/FastAPI);
- `stage=turn` i `stage=ragger_search`: nieoczekiwane wyjątki w turze (bot-core);
- `stage=mock_bank`: transport, HTTP 5xx, odpowiedź spoza kontraktu. Kody biznesowe 4xx
  (np. `not_owner`) i timeouty z budżetu to normalne stany produktu — nie są zgłaszane;
- `stage=openrouter`: błędy klienta OpenRouter (klasyfikator / answerer), bez treści rozmowy.

**Poza Sentry:** zakładka Debug (admin) trzyma lokalny ślad tury (D-105); Langfuse —
trace'y rozmów gdy ustawione `LANGFUSE_*` (EVAL-04). Retencja śladu/nagrań: OPS-02.

## Weryfikacja

`services/bot-core/tests/test_bot_core_monitoring.py` i
`services/mock-bank/tests/test_mock_bank_monitoring.py` podstawiają transport
przechwytujący (bez sieci) i sprawdzają, że PAN, NRB, PESEL, e-mail, sekret i wypowiedź
z wyjątku, nagłówków, zapytania i ciała żądania nie ma w zdarzeniu (R-09).

## Luki do produkcji

Brak założonych projektów i DSN w Sentry; UI (React) bez monitoringu; przed włączeniem
ingestii w środowisku docelowym powtórzyć weryfikację zdarzenia wychodzącego na danych
syntetycznych. Token CI do uploadu (jeśli kiedyś) nie jest DSN-em i nie trafia do przeglądarki.
