"""Monitoring błędów Sentry (SH-09, AGENTS.md, D-83): wyłączony bez DSN, tylko metadane techniczne.

Zdarzenie jest budowane od zera z allowlisty (`_scrub`): typ i moduł wyjątku, ramki
(moduł, funkcja, linia), tag `service`/`stage`, środowisko i wydanie. Nigdy: treść wyjątku,
zmienne lokalne, kod źródłowy, ścieżki bezwzględne, nagłówki, URL, ciała żądań, breadcrumbs,
wypowiedzi, transkrypty ani dane persony. Replay, profilowanie, tracing i logi są wyłączone.
Ten moduł jest celowo identyczny w bot-core i mock-bank (brak wspólnej biblioteki).
"""

from typing import Any

import sentry_sdk
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.integrations.starlette import StarletteIntegration
from sentry_sdk.transport import Transport

_ALLOWED_TAGS = frozenset({"service", "stage"})


def _scrub(event: Any, hint: Any) -> Any:
    """Przebudowuje zdarzenie z allowlisty; zdarzenia bez wyjątku są odrzucane."""
    values = (event.get("exception") or {}).get("values") or []
    if not values:
        return None
    clean_values = [
        {
            "type": value.get("type"),
            "module": value.get("module"),
            "stacktrace": {
                "frames": [
                    {
                        "module": frame.get("module"),
                        "function": frame.get("function"),
                        "lineno": frame.get("lineno"),
                        "in_app": frame.get("in_app"),
                    }
                    for frame in (value.get("stacktrace") or {}).get("frames") or []
                ]
            },
        }
        for value in values
    ]
    return {
        "event_id": event.get("event_id"),
        "timestamp": event.get("timestamp"),
        "platform": event.get("platform"),
        "level": event.get("level"),
        "release": event.get("release"),
        "environment": event.get("environment"),
        "tags": {k: v for k, v in (event.get("tags") or {}).items() if k in _ALLOWED_TAGS},
        "exception": {"values": clean_values},
    }


def init_monitoring(
    service: str,
    *,
    dsn: str,
    environment: str,
    release: str = "",
    transport: type[Transport] | Transport | None = None,
) -> bool:
    """Włącza Sentry tylko przy niepustym DSN. Zwraca, czy monitoring jest aktywny."""
    if not dsn:
        return False
    try:
        sentry_sdk.init(
            dsn=dsn,
            environment=environment,
            release=release or None,
            auto_session_tracking=False,
            include_local_variables=False,
            include_source_context=False,
            max_request_body_size="never",
            max_breadcrumbs=0,
            default_integrations=False,
            auto_enabling_integrations=False,
            integrations=[StarletteIntegration(), FastApiIntegration()],
            before_send=_scrub,
            transport=transport,
        )
        sentry_sdk.get_global_scope().set_tag("service", service)
    except Exception:  # noqa: BLE001 - awaria monitoringu nie psuje aplikacji
        return False
    return True


def capture_technical_error(stage: str, exc: BaseException) -> None:
    """Zgłasza nieoczekiwaną awarię (np. mock-bank, OpenRouter) jako błąd techniczny.

    Bez efektu, gdy monitoring jest wyłączony; sama nigdy nie rzuca wyjątku.
    """
    try:
        with sentry_sdk.new_scope() as scope:
            scope.set_tag("stage", stage)
            sentry_sdk.capture_exception(exc)
    except Exception:  # noqa: BLE001, S110
        pass
