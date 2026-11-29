"""Metric and money regressions, independent synthetic oracle, no network."""

import runpy
from decimal import Decimal
from pathlib import Path

import pytest

API = runpy.run_path(str(Path(__file__).resolve().parents[1] / "intents/evaluate.py"))


@pytest.fixture(autouse=True)
def forbid_live_http(monkeypatch):
    import httpx

    def forbidden(*args, **kwargs):
        raise AssertionError("Live HTTP forbidden in eval tests; inject MockTransport")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", forbidden)


def test_exact_sets_single_matrix_slots_and_failed_rows_keep_denominators():
    rows = [
        {"id": "a", "expected_intent": "thanks", "expected_slots": {}},
        {"id": "b", "expected_intent": "balance_check", "expected_slots": {}},
        {"id": "c", "expected_intent": ["thanks", "goodbye"], "expected_slots": {}},
    ]
    results = [
        {"id": "a", "intents": ["thanks"], "slots": {}, "clarify": False},
        {"id": "b", "intents": [], "slots": None, "clarify": False},
        {"id": "c", "intents": ["goodbye", "thanks"], "slots": {}, "clarify": True},
    ]
    report = API["metrics"](rows, results)
    assert report["accuracy"] == 2 / 3
    assert report["single_accuracy"] == 0.5 and report["multi_accuracy"] == 1.0
    assert report["confusion_matrix"]["balance_check"]["__error_or_multi__"] == 1
    assert report["confusion_matrix"]["thanks"]["thanks"] == 1
    assert report["slot_exact_match"] == 2 / 3
    assert report["clarification_accuracy"] == 1.0
    assert report["per_label"]["thanks"]["recall"] == 1.0


def test_budget_reserves_before_spend_and_blocks_next_request_at_limit(tmp_path):
    ledger = API["BudgetLedger"](tmp_path / "cost.json", Decimal("0.95"))
    ledger.reserve(Decimal("0.6"))
    ledger.settle(Decimal("0.59"))
    assert ledger.spent == Decimal("0.59")
    with pytest.raises(API["BudgetError"]):
        ledger.reserve(Decimal("0.36"))  # must stay strictly below cap
    ledger.close()
    reopened = API["BudgetLedger"](tmp_path / "cost.json", Decimal("0.95"))
    assert reopened.spent == Decimal("0.59")
    reopened.close()


def test_crash_or_missing_usage_keeps_reservation_and_stops_restarts(tmp_path):
    path = tmp_path / "cost.json"
    ledger = API["BudgetLedger"](path, Decimal("0.95"))
    ledger.reserve(Decimal("0.01"))
    ledger.close()  # simulate crash/timeout before settle
    reopened = API["BudgetLedger"](path, Decimal("0.95"))
    with pytest.raises(API["BudgetError"], match="unsettled"):
        reopened.reserve(Decimal("0.01"))
    reopened.close()


def test_unknown_or_underestimated_cost_stops_instead_of_releasing_budget(tmp_path):
    ledger = API["BudgetLedger"](tmp_path / "cost.json", Decimal("0.95"))
    ledger.reserve(Decimal("0.01"))
    with pytest.raises(API["BudgetError"], match="reservation"):
        ledger.settle(Decimal("0.02"))
    with pytest.raises(API["BudgetError"]):
        ledger.reserve(Decimal("0.01"))
    assert ledger.spent == Decimal("0.02")
    ledger.close()


def test_concurrent_evaluation_cannot_share_budget(tmp_path):
    path = tmp_path / "cost.json"
    ledger = API["BudgetLedger"](path, Decimal("0.95"))
    with pytest.raises(API["BudgetError"], match="locked"):
        API["BudgetLedger"](path, Decimal("0.95"))
    ledger.close()


def test_budget_denial_prevents_billable_http_request(tmp_path):
    import httpx
    from bot_core.llm_classifier import LLMClassifier
    from bot_core.openrouter import OpenRouterClient

    ledger = API["BudgetLedger"](tmp_path / "cost.json", Decimal("0.00001"))

    def forbidden(request):
        raise AssertionError("HTTP must not happen when budget is insufficient")

    client = OpenRouterClient("fake", budget=ledger, transport=httpx.MockTransport(forbidden))
    with pytest.raises(API["BudgetError"], match="budget"):
        LLMClassifier(client).classify("Dzień dobry")
    assert ledger.spent == 0
    ledger.close()


def test_cli_without_key_reports_unmeasured_instead_of_fabricating_accuracy(tmp_path):
    import json
    import os
    import shutil
    import subprocess
    import sys

    source = Path(__file__).resolve().parents[1] / "intents"
    sandbox = tmp_path / "datasets/intents"
    sandbox.mkdir(parents=True)
    for name in ("evaluate.py", "validate.py", "test-v1.yaml"):
        shutil.copy(source / name, sandbox / name)
    (tmp_path / "docs").mkdir()
    shutil.copy(source.parents[1] / "docs/intents.md", tmp_path / "docs/intents.md")
    script = sandbox / "evaluate.py"
    output = tmp_path / "report.json"
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith("BOT_CORE_") and k != "OPENROUTER_API_KEY"
    }
    env["OPENROUTER_API_KEY"] = ""
    # Fixed interpreter/script and temporary output, no shell or arbitrary executable.
    result = subprocess.run(  # noqa: S603
        [sys.executable, str(script), "--output", str(output)],
        env=env,
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 2
    report = json.loads(output.read_text())
    assert report["status"] == "blocked_missing_key" and report["cost_usd"] == "0"
    assert report["metrics"] is None and report["results"] == []
    assert "not measured" in output.with_suffix(".md").read_text()


@pytest.mark.parametrize("busy", [False, True])
def test_restarting_with_settled_ledger_refuses_paid_replay_and_keeps_report(
    tmp_path,
    monkeypatch,
    busy,
):
    import shutil
    import sys

    here = tmp_path / "datasets/intents"
    here.mkdir(parents=True)
    source = Path(__file__).resolve().parents[1] / "intents/test-v1.yaml"
    shutil.copy(source, here / "test-v1.yaml")
    (tmp_path / "docs").mkdir()
    shutil.copy(source.parents[2] / "docs/intents.md", tmp_path / "docs/intents.md")
    path = here / "reports/core-02-budget.json"
    ledger = API["BudgetLedger"](path)
    ledger.reserve(Decimal("0.01"))
    ledger.settle(Decimal("0.001"))
    if not busy:
        ledger.close()
    report = here / "reports/core-02-v1.1.json"
    report.write_text('{"original_checkpoint": true}')
    globals_ = API["main"].__globals__

    def forbidden_client(*args, **kwargs):
        raise AssertionError("No transport may be constructed when replay is refused")

    monkeypatch.setitem(globals_, "OpenRouterClient", forbidden_client)
    monkeypatch.setitem(globals_, "HERE", here)
    monkeypatch.setattr(sys, "argv", ["evaluate", "--output", str(report)])
    assert API["main"]() == 2
    assert report.read_text() == '{"original_checkpoint": true}'
    if busy:
        ledger.close()


def test_manually_reconciled_unbilled_request_can_use_remaining_budget(tmp_path):
    import json

    path = tmp_path / "cost.json"
    path.write_text(json.dumps([{"reserved": "0.006", "cost": "0", "state": "unbilled"}]))
    ledger = API["BudgetLedger"](path)
    ledger.reserve(Decimal("0.01"))
    ledger.settle(Decimal("0.001"))
    assert ledger.spent == Decimal("0.001")
    ledger.close()
