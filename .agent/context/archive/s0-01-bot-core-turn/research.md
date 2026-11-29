# Research — s0-01-bot-core-turn

| Fakt | Źródło |
|---|---|
| FastAPI 0.163 ma natywne SSE: `fastapi.sse.EventSourceResponse` + `ServerSentEvent` (yield z path operation, także POST); bez nowej zależności | `.venv/.../fastapi/sse.py` |
| FastAPI 0.163 ma wbudowaną telemetrię OpenTelemetry; eksport OTLP tylko przy `auto_configure` (domyślnie False, chyba że `FASTAPI_OTEL_AUTO_CONFIGURE=true`); eksportera SDK nie mamy w locku | `fastapi/telemetry/_api.py`, `_runtime.py`, `uv pip list` |
| pydantic-settings nie jest jeszcze zależnością bot-core | `services/bot-core/pyproject.toml` |
| Kontrakt tury i wiedzy | ADR 0001 §2, §3, §5; D-78, D-79, D-84, D-85 |
| Ryzyka do pokrycia w S0 | `docs/testing-strategy.md` R-03, R-05, R-11, R-13 (+ walidacja wejścia) |
| Znane ostrzeżenie testów: `StarletteDeprecationWarning` (httpx w TestClient) — decyzja: zostaje `httpx`, bez `httpx2` | decyzja koordynatora 2026-11-29 |
