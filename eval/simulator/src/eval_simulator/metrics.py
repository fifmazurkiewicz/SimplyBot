"""EVAL-03 thin: agregacja metryk z lokalnego raportu EVAL-02 (score/reason)."""

from __future__ import annotations

import json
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
    for row in results:
        if not isinstance(row, dict):
            raise ValueError("EVAL-02 result row must be an object")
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
        "failures": failures,
    }


def summary_markdown(summary: dict[str, Any]) -> str:
    lines = [
        "# EVAL-03 — metryki z raportu EVAL-02",
        "",
        f"Model: `{summary.get('model')}`.",
        f"Scenariusze: **{summary['scenarios_total']}** "
        f"(pass={summary['pass_count']}, fail={summary['fail_count']}).",
        f"task_success_rate: **{summary['task_success_rate']}**.",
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
