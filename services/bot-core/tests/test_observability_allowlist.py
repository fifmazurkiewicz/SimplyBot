"""SB-observability-f3: logi i UI zawierają tylko dozwolone metadane (docs/observability.md)."""

from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SOURCES = (
    "services/bot-core/src",
    "services/mock-bank/src",
    "voice/gateway/src",
    "libs/logbuffer/src",
)

# Klucze `extra=` w logach: etykiety, kody powodu, opóźnienia, nieprzezroczyste identyfikatory.
ALLOWED_EXTRA_KEYS = frozenset(
    {
        "stage",
        "failure_reason",
        "guardrail",
        "latency_ms",
        "conversation_id",
        "account_id",
        "role",
        "by",
        "login_present",
        "status",
        "duration_ms",
        "intent",
        "kind",
    }
)
# Wywołania z `extra=<nie-literał>` — tylko te funkcje budujące słownik z allowlisty.
ALLOWED_NON_LITERAL = frozenset({"latency.log_extra"})


def _extra_usages() -> list[tuple[str, ast.keyword]]:
    found: list[tuple[str, ast.keyword]] = []
    for source in SOURCES:
        for path in sorted((ROOT / source).rglob("*.py")):
            tree = ast.parse(path.read_text("utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                func = ast.unparse(node.func)
                if not re.search(
                    r"\b(log|logger|logging|_access)\b.*\.(debug|info|warning|error|exception)",
                    func,
                ):
                    continue
                found.extend(
                    (f"{path.relative_to(ROOT)}:{node.lineno}", kw)
                    for kw in node.keywords
                    if kw.arg == "extra"
                )
    return found


def test_log_extra_keys_are_limited_to_the_metadata_allowlist() -> None:
    usages = _extra_usages()
    assert usages, "skaner nie znalazł żadnego logu z extra= — sprawdź wzorzec"
    violations: list[str] = []
    for where, kw in usages:
        if isinstance(kw.value, ast.Dict):
            for key in kw.value.keys:
                name = ast.literal_eval(key) if isinstance(key, ast.Constant) else "<dynamic>"
                if name not in ALLOWED_EXTRA_KEYS:
                    violations.append(f"{where}: klucz {name!r}")
        elif isinstance(kw.value, ast.Call) and ast.unparse(kw.value.func) in ALLOWED_NON_LITERAL:
            continue
        else:
            violations.append(f"{where}: extra={ast.unparse(kw.value)}")
    assert violations == []


def test_ui_has_no_console_output_or_monitoring_sdk() -> None:
    offenders: list[str] = []
    for path in sorted((ROOT / "ui/src").rglob("*.ts*")):
        if ".test." in path.name or "/test/" in str(path):
            continue
        text = path.read_text("utf-8")
        if re.search(r"\bconsole\.(log|info|warn|error|debug)\(", text):
            offenders.append(f"{path.relative_to(ROOT)}: console.*")
        if re.search(r"@sentry|sentry\.io|posthog|datadog", text, re.IGNORECASE):
            offenders.append(f"{path.relative_to(ROOT)}: SDK monitoringu")
    assert offenders == []
