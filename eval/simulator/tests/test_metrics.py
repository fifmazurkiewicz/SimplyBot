"""EVAL-03 thin: agregacja task_success_rate z raportu EVAL-02 (fixture, offline)."""

from __future__ import annotations

import json
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest
from eval_simulator.metrics import (
    aggregate_report,
    summarize_report_file,
    summary_markdown,
    write_metrics_summary,
)

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "eval02-mixed-report.json"


def test_aggregate_fixture_task_success_rate_and_counts() -> None:
    report = json.loads(FIXTURE.read_text(encoding="utf-8"))
    summary = aggregate_report(report)
    assert summary["task"] == "EVAL-03"
    assert summary["source_task"] == "EVAL-02"
    assert summary["scenarios_total"] == 3
    assert summary["pass_count"] == 2
    assert summary["fail_count"] == 1
    assert summary["task_success_rate"] == round(2 / 3, 6)
    assert summary["failures"] == [{"scenario_id": "SC-01", "reason": "caller gave up"}]
    md = summary_markdown(summary)
    assert "task_success_rate" in md and "SC-01" in md and "caller gave up" in md


def test_write_metrics_summary_beside_report(tmp_path: Path) -> None:
    report_path = tmp_path / "run.json"
    report_path.write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")
    summary = summarize_report_file(report_path)
    json_path, md_path = write_metrics_summary(report_path, summary)
    assert json_path == tmp_path / "run.metrics.json"
    assert md_path == tmp_path / "run.metrics.md"
    written = json.loads(json_path.read_text(encoding="utf-8"))
    assert written["task_success_rate"] == round(2 / 3, 6)
    assert "pass=2" in md_path.read_text(encoding="utf-8")


def test_cli_summarize_report_writes_metrics(tmp_path: Path) -> None:
    report_path = tmp_path / "fixture.json"
    report_path.write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")
    completed = subprocess.run(  # noqa: S603 — lokalny interpreter, stałe argv
        [
            sys.executable,
            "-m",
            "eval_simulator",
            "--summarize-report",
            str(report_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr or completed.stdout
    assert "task_success_rate=0.666667" in completed.stdout
    assert "pass=2 fail=1" in completed.stdout
    metrics = json.loads((tmp_path / "fixture.metrics.json").read_text(encoding="utf-8"))
    assert metrics["fail_count"] == 1
    assert (tmp_path / "fixture.metrics.md").is_file()


def test_cost_and_turn_metrics_from_report() -> None:
    summary = aggregate_report(
        {
            "results": [
                {"scenario_id": "A", "score": 1.0, "turns": 2, "cost_usd": "0.010"},
                {"scenario_id": "B", "score": 0.0, "turns": 4, "cost_usd": "0.020", "reason": "x"},
            ]
        }
    )
    assert summary["total_cost_usd"] == "0.030"
    assert summary["avg_turns"] == 3.0
    assert Decimal(summary["cost_per_turn_usd"]) == Decimal("0.005")
    assert "0.030 USD" in summary_markdown(summary)


def test_malformed_cost_or_turns_rejected() -> None:
    for row in ({"cost_usd": "-1"}, {"cost_usd": "abc"}, {"turns": -1}, {"turns": True}):
        with pytest.raises(ValueError):
            aggregate_report({"results": [{"score": 1.0, **row}]})
