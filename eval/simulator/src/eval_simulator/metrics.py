"""EVAL-03 thin: agregacja metryk z lokalnego raportu EVAL-02 (score/reason)."""

from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any


def aggregate_report(report: dict[str, Any]) -> dict[str, Any]:
    """Policz task_success_rate i liczby pass/fail z wyników EVAL-02."""
    results = report.get("results")
    if not isinstance(results, list):
        raise ValueError("EVAL-02 report missing results list")

    pass_count = 0
    fail_count = 0
    failures: list[dict[str, str]] = []
    total_cost = Decimal(0)
    total_turns = 0
    for row in results:
        if not isinstance(row, dict):
            raise ValueError("EVAL-02 result row must be an object")
        total_cost += _decimal(row.get("cost_usd", "0"))
        total_turns += _int(row.get("turns", 0))
        score = row.get("score", float(bool(row.get("as_expected"))))
        try:
            passed = float(score) >= 1.0
        except (TypeError, ValueError) as error:
            raise ValueError(f"invalid score in report: {score!r}") from error
        if passed:
            pass_count += 1
        else:
            fail_count += 1
            failures.append(
                {
                    "scenario_id": str(row.get("scenario_id", "")),
                    "reason": str(row.get("reason", "")).strip(),
                }
            )

    total = pass_count + fail_count
    rate = (pass_count / total) if total else 0.0
    return {
        "task": "EVAL-03",
        "source_task": "EVAL-02",
        "model": report.get("model"),
        "scenarios_total": total,
        "pass_count": pass_count,
        "fail_count": fail_count,
        "task_success_rate": round(rate, 6),
        "total_cost_usd": str(total_cost),
        "avg_turns": round(total_turns / total, 3) if total else 0.0,
        # Raport nie ma czasu rozmowy, więc koszt/min poza zakresem; koszt na turę to proxy.
        "cost_per_turn_usd": str(total_cost / total_turns) if total_turns else "0",
        "failures": failures,
    }


def _decimal(value: Any) -> Decimal:
    try:
        result = Decimal(str(value))
    except InvalidOperation as error:
        raise ValueError(f"invalid cost_usd in report: {value!r}") from error
    if not result.is_finite() or result < 0:
        raise ValueError(f"invalid cost_usd in report: {value!r}")
    return result


def _int(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"invalid turns in report: {value!r}")
    return value


def summary_markdown(summary: dict[str, Any]) -> str:
    lines = [
        "# EVAL-03 — metryki z raportu EVAL-02",
        "",
        f"Model: `{summary.get('model')}`.",
        f"Scenariusze: **{summary['scenarios_total']}** "
        f"(pass={summary['pass_count']}, fail={summary['fail_count']}).",
        f"task_success_rate: **{summary['task_success_rate']}**.",
        f"Koszt łącznie: **{summary['total_cost_usd']} USD**, "
        f"śr. tur: **{summary['avg_turns']}**, koszt/turę: **{summary['cost_per_turn_usd']} USD**.",
        "",
    ]
    failures = summary.get("failures") or []
    if failures:
        lines += ["## Failures", ""]
        for row in failures:
            reason = row.get("reason") or "(brak powodu)"
            lines.append(f"- **{row.get('scenario_id') or '?'}:** {reason}")
        lines.append("")
    return "\n".join(lines)


def write_metrics_summary(report_path: Path, summary: dict[str, Any]) -> tuple[Path, Path]:
    """Zapisz `{stem}.metrics.json` i `.metrics.md` obok raportu EVAL-02."""
    stem = report_path.with_suffix("")
    if stem.name.endswith(".metrics"):
        stem = stem.with_suffix("")
    json_path = Path(f"{stem}.metrics.json")
    md_path = Path(f"{stem}.metrics.md")
    json_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(summary_markdown(summary), encoding="utf-8")
    return json_path, md_path


def summarize_report_file(report_path: Path) -> dict[str, Any]:
    payload = json.loads(report_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("EVAL-02 report must be a JSON object")
    return aggregate_report(payload)
