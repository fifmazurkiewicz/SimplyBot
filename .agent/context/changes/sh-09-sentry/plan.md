# Plan — sh-09-sentry

Zaakceptowane przez koordynatora (upoważnienie właściciela).

**Decyzja:** oficjalne `sentry-sdk[fastapi]`; `monitoring.py` w bot-core i mock-bank (identyczne
kopie, brak wspólnej biblioteki — workspace nie ma libs/). Wyłączone bez DSN. Zdarzenie
przebudowywane od zera w `before_send` (allowlista), nie czyszczone denylistą: nowe pola SDK
nie przeciekną. Wyłączone: replay, profiling, tracing, sesje, breadcrumbs, zmienne lokalne,
kod źródłowy, auto-integracje. `main.py`: jedno wywołanie `init_monitoring` per serwis.
**Alternatywy odrzucone:** denylista PII (kruche); `LoggingIntegration` (logi mogą mieć treść).
**Zgłaszane:** wyjątki FastAPI, `turn`, `ragger_search`, `mock_bank` (transport/5xx/poza
kontraktem; 4xx biznesowe nie). OpenRouter: helper gotowy, wpięcie po scaleniu CORE-02.

## Scenariusze ryzyka (R-09, ocena do potwierdzenia przez właściciela)

| Scenariusz | Wpływ | Prawd. | Test |
|---|---|---|---|
| Dane osobowe/sekret trafiają do Sentry z wyjątku, nagłówków, zapytania, ciała | średni | średnie | zdarzenie na PAN/NRB/PESEL/e-mail/sekret/wypowiedź, transport przechwytujący, oba serwisy |
| **Nadużycie:** rozmówca wymusza błąd z danymi w komunikacie wyjątku | średni | średnie | treść wyjątku nie wychodzi |
| Monitoring włączony przypadkiem bez DSN | średni | niskie | `dsn is None` po `create_app` |
| Szum: normalne 4xx banku zgłaszane jako awarie | niski | średnie | `not_owner` nie generuje zdarzenia |
| Awaria mock-banku niewidoczna | średni | średnie | 503 → zdarzenie `stage=mock_bank` bez treści |
