# Plan — SB-sentry-usuniecie

**Karta:** SB-sentry-usuniecie · F1 · P1 · decyzja właściciela accepted 2026-12-19

## Cel

Produkt nie obiecuje monitoringu Sentry, którego właściciel nie chce. Usunąć kod, bibliotekę, testy, zmienne i dokumentację Sentry.

## Acceptance

1. Brak `monitoring.py`, `sentry-sdk`, pól `sentry_dsn`/`sentry_release` i testów SH-09.
2. Awarie tury, wiedzy i mock-banku nadal kończą się lokalnym logiem; rozmowa nie pada.
3. Bieżąca dokumentacja produktu nie opisuje konfiguracji Sentry; `docs/monitoring.md` usunięty.
4. `docs/vision.md` ma wpis D-118 (D-117 na `origin/main` to granica Raggera).
5. `ruff`, `mypy`, `pytest` zielone.

## Poza zakresem

- `AGENTS.md` (blok agent-toolkit).
- Historyczne raporty eval i archiwum `.agent/context`.
- Przywrócenie Sentry — pytanie do właściciela po zmianie.

## Ryzyka tej zmiany

| Scenariusz | Wpływ | Prawd. | Głębokość |
|---|---|---|---|
| Produkt nadal instaluje albo dokumentuje Sentry | średni | średnie | test braku SDK, modułów, pól i bieżących docs |
| Po usunięciu hooka awaria tury przestaje dawać komunikat techniczny | średni | niskie | istniejące testy tury + smoke importu aplikacji |
