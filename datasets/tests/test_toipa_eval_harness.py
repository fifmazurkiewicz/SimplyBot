"""Testy czystej logiki harnessu H4/EVAL-03 (bez sieci)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_SPEC = importlib.util.spec_from_file_location(
    "toipa_eval_harness", ROOT / "scripts" / "toipa_eval_harness.py"
)
assert _SPEC and _SPEC.loader
h = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(h)


def final(**kw: object) -> dict[str, object]:
    return {"intent": "fees_question", "route": "knowledge", "citations": [], **kw}


def test_d106_matrix_expectations_ids_2_3_7_are_clarify_without_ragger() -> None:
    sc = {s["id"]: s["turns"][0] for s in h.load_scenarios()}
    for i in ("2", "3", "7"):
        assert sc[i]["direction"] == "clarify"
        assert sc[i]["ragger"] == "none"
    assert sc["5"]["direction"] == "answer"  # D-114: cała bankowa grupa wiedzy
    assert len(h.load_scenarios()) == 17


def test_clarify_without_debug_is_inferred_from_final() -> None:
    obs = h.observe(final(clarification_needed=True), None)
    assert obs["direction"] == "clarify"
    assert h.judge({"direction": "clarify", "ragger": "none"}, obs) == []


def test_guessed_answer_and_unneeded_ragger_are_reported() -> None:
    dbg = {"outcome": {"reason": "answer_with_citation"}, "ragger": {"response": {}}}
    obs = h.observe(final(citations=[{}]), dbg)
    fails = h.judge({"direction": "clarify", "ragger": "none"}, obs)
    assert len(fails) == 2
    assert "ragger: zbędne wywołanie" in fails


def test_missing_ragger_and_wrong_product_fail() -> None:
    obs = h.observe(final(product_id=None), {"outcome": {"reason": "abstain"}})
    fails = h.judge({"ragger": "call", "product": "konto_aurum"}, obs)
    assert "ragger: brakujące wywołanie" in fails
    assert any(f.startswith("product") for f in fails)


def test_percentile_and_aggregate() -> None:
    assert h.percentile([1, 2, 3, 4], 50) == 2
    assert h.percentile([], 95) is None
    good = h.observe(final(clarification_needed=True, latency_ms={"turn_total_ms": 100}), None)
    exp = {"direction": "clarify", "intents": ["fees_question"]}
    turn = {"expect": exp, "obs": good, "wall_ms": 120, "fails": h.judge(exp, good)}
    bad = dict(turn, fails=["direction: x"])
    runs = [[{"id": "1", "name": "a", "turns": [turn]}], [{"id": "1", "name": "a", "turns": [bad]}]]
    m = h.aggregate(runs, 0.0004, 0.0012)
    assert m["task_success"] == 0.5 and m["intent_accuracy"] == 1.0
    assert m["latency_turn_ms"]["p95"] == 100.0
    assert "| 50% |" in h.render_md({"label": "x", "when": "t", "note": ""}, m)


def test_quality_gate_passes_metrics_at_policy_boundaries() -> None:
    metrics = {
        "runs": 2,
        "task_success": 0.75,
        "intent_accuracy": 0.9,
        "timeouts": 0,
        "ragger_missing": 0,
        "ragger_unneeded": 1,
        "latency_turn_ms": {"p95": 15_000},
    }
    policy = {
        "min_runs": 2,
        "min_task_success": 0.75,
        "min_intent_accuracy": 0.9,
        "max_timeouts": 0,
        "max_ragger_missing": 0,
        "max_ragger_unneeded": 1,
        "max_turn_p95_ms": 15_000,
    }

    gate = h.evaluate_thresholds(metrics, policy)

    assert gate == {"passed": True, "violations": []}


def test_quality_gate_fails_closed_for_regressions_and_missing_metrics() -> None:
    metrics = {
        "runs": 1,
        "task_success": 0.5,
        "intent_accuracy": None,
        "timeouts": 2,
        "ragger_missing": 1,
        "ragger_unneeded": 3,
        "latency_turn_ms": {"p95": None},
    }
    policy = {
        "min_runs": 2,
        "min_task_success": 0.75,
        "min_intent_accuracy": 0.9,
        "max_timeouts": 0,
        "max_ragger_missing": 0,
        "max_ragger_unneeded": 1,
        "max_turn_p95_ms": 15_000,
    }

    gate = h.evaluate_thresholds(metrics, policy)

    assert gate["passed"] is False
    assert {row["metric"] for row in gate["violations"]} == set(policy)
    assert any(row["reason"] == "missing" for row in gate["violations"])


def test_cost_preflight_uses_conservative_turn_upper_bound() -> None:
    scenarios = [
        {"turns": [{"say": "a"}]},
        {"turns": [{"say": "b"}, {"say": "c"}]},
    ]

    estimated = h.estimate_cost_upper_bound(
        scenarios, runs=2, usd_classify=0.0035, usd_answer=0.009
    )

    assert estimated == 0.075


def test_cli_refuses_over_budget_before_credentials_or_network(
    monkeypatch, tmp_path: Path, capsys
) -> None:
    monkeypatch.delenv("ADMIN_LOGIN", raising=False)
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    monkeypatch.delenv("BOT_CORE_ADMIN_LOGIN", raising=False)
    monkeypatch.delenv("BOT_CORE_ADMIN_PASSWORD", raising=False)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "toipa_eval_harness.py",
            "--runs",
            "2",
            "--only",
            "1",
            "--max-estimated-cost",
            "0.001",
            "--out-dir",
            str(tmp_path),
        ],
    )

    assert h.main() == 2
    assert "przekracza limit 0.001 USD" in capsys.readouterr().err


def test_report_cli_persists_metrics_and_returns_failure_for_regression(
    monkeypatch, tmp_path: Path
) -> None:
    raw_path = tmp_path / "raw.json"
    policy_path = tmp_path / "policy.json"
    run = [
        {
            "id": "1",
            "name": "synthetic",
            "turns": [
                {
                    "expect": {"direction": "answer"},
                    "obs": {
                        "intent": "fees_question",
                        "turn_ms": 100,
                        "timeout": False,
                        "citations": 0,
                        "direction": "abstain",
                        "llm_calls_est": 1,
                    },
                    "wall_ms": 120,
                    "fails": ["direction"],
                }
            ],
        }
    ]
    raw_path.write_text(
        json.dumps(
            {
                "meta": {"label": "raw", "when": "now", "note": "", "usd": [0, 0]},
                "runs": [run],
            }
        ),
        encoding="utf-8",
    )
    policy_path.write_text(json.dumps({"min_task_success": 1.0}), encoding="utf-8")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "toipa_eval_harness.py",
            "--report",
            str(raw_path),
            "--thresholds",
            str(policy_path),
            "--out-dir",
            str(tmp_path),
            "--label",
            "checked",
        ],
    )

    assert h.main() == 1
    payload = json.loads((tmp_path / "checked.json").read_text(encoding="utf-8"))
    assert payload["metrics"]["task_success"] == 0
    assert payload["gate"]["passed"] is False
