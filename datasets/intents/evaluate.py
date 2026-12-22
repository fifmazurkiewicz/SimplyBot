#!/usr/bin/env python3
"""Evaluate frozen gold v1.1 with one request per row and a durable USD budget.

Run: uv run python datasets/intents/evaluate.py
Never prints inputs, provider bodies, credentials or exception details.
"""

import argparse
import fcntl
import hashlib
import json
import os
import runpy
from collections import Counter
from decimal import Decimal
from pathlib import Path

import yaml
from bot_core.config import Settings
from bot_core.decisions import MODEL, DecisionsClient
from bot_core.intent_classifier import CRITERIA, PROMPT, DecisionsClassifier
from bot_core.openrouter import OpenRouterError

HERE = Path(__file__).resolve().parent
VALIDATOR = runpy.run_path(str(HERE / "validate.py"))
# Kept in the report schema; the decision-model eval (D-132) has no uncertain prior spend.
PRIOR_UNKNOWN_RESERVE = Decimal("0")
EVAL_LIMIT = Decimal("0.94")


class BudgetError(RuntimeError):
    """Stop paid work, retaining every unresolved reservation."""


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)
    # Persist the rename before a billable request, not just the temporary bytes.
    descriptor = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


class BudgetLedger:
    def __init__(self, path, limit=Decimal("0.95")):
        if not limit.is_finite() or not 0 < limit <= Decimal("0.95"):
            raise BudgetError("invalid budget limit")
        self.path = path
        self.limit = limit
        path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = path.with_suffix(".lock").open("a")
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            self.lock.close()
            raise BudgetError("budget ledger locked") from None
        try:
            self.entries = json.loads(path.read_text()) if path.exists() else []
            if not isinstance(self.entries, list):
                raise ValueError
            for entry in self.entries:
                if set(entry) != {"reserved", "cost", "state"}:
                    raise ValueError
                if entry["state"] not in ("reserved", "settled", "stopped", "unbilled"):
                    raise ValueError
                amounts = [entry["reserved"]]
                if entry["cost"] is not None:
                    amounts.append(entry["cost"])
                elif entry["state"] == "settled":
                    raise ValueError
                if entry["state"] == "unbilled" and entry["cost"] != "0":
                    raise ValueError
                if any(not Decimal(x).is_finite() or Decimal(x) < 0 for x in amounts):
                    raise ValueError
        except (ValueError, TypeError, KeyError, ArithmeticError):
            self.close()
            raise BudgetError("invalid budget ledger") from None

    @property
    def spent(self):
        return sum((Decimal(e["cost"]) for e in self.entries if e["cost"] is not None), Decimal(0))

    def reserve(self, amount):
        if any(e["state"] not in ("settled", "unbilled") for e in self.entries):
            raise BudgetError("unsettled reservation; do not retry")
        if not amount.is_finite() or amount <= 0 or self.spent + amount >= self.limit:
            raise BudgetError("budget prevents next request")
        self.entries.append({"reserved": str(amount), "cost": None, "state": "reserved"})
        save_json(self.path, self.entries)

    def settle(self, cost):
        entry = self.entries[-1]
        if entry["state"] != "reserved" or not cost.is_finite() or cost < 0:
            raise BudgetError("invalid settlement")
        entry["cost"] = str(cost)
        stopped = cost > Decimal(entry["reserved"]) or self.spent >= self.limit
        entry["state"] = "stopped" if stopped else "settled"
        save_json(self.path, self.entries)
        if stopped:
            raise BudgetError("usage exceeds reservation; stop")

    def close(self):
        self.lock.close()


def labels(value):
    return set([value] if isinstance(value, str) else value)


def metrics(rows, results):
    by_id = {result["id"]: result for result in results}
    counts = Counter()
    matrix = {}
    per_label = {}
    for row in rows:
        expected = labels(row["expected_intent"])
        result = by_id.get(row["id"], {})
        predicted = set(result.get("intents", []))
        group = "single" if len(expected) == 1 else "multi"
        counts[group] += 1
        counts["correct"] += expected == predicted
        counts[group + "_correct"] += expected == predicted
        counts["slots"] += result.get("slots") == row["expected_slots"]
        need_clarify = len(expected) > 1 or "unclear" in expected
        counts["clarify"] += "clarify" in result and result["clarify"] == need_clarify
        if group == "single":
            gold = next(iter(expected))
            pred = next(iter(predicted)) if len(predicted) == 1 else "__error_or_multi__"
            column = matrix.setdefault(gold, {})
            column[pred] = column.get(pred, 0) + 1
        for label in expected | predicted:
            stats = per_label.setdefault(label, Counter())
            stats["tp"] += label in expected and label in predicted
            stats["fp"] += label not in expected and label in predicted
            stats["fn"] += label in expected and label not in predicted
    for stats in per_label.values():
        stats["precision"] = stats["tp"] / max(stats["tp"] + stats["fp"], 1)
        stats["recall"] = stats["tp"] / max(stats["tp"] + stats["fn"], 1)
    # Full matrix with explicit error/multi column, including zero cells.
    all_labels = sorted(per_label)
    matrix = {
        gold: {pred: column.get(pred, 0) for pred in [*all_labels, "__error_or_multi__"]}
        for gold, column in sorted(matrix.items())
    }
    total = len(rows)
    return {
        "accuracy": counts["correct"] / total,
        "single_accuracy": counts["single_correct"] / max(counts["single"], 1),
        "multi_accuracy": counts["multi_correct"] / max(counts["multi"], 1),
        "slot_exact_match": counts["slots"] / total,
        "clarification_accuracy": counts["clarify"] / total,
        "confusion_matrix": matrix,
        "per_label": dict(sorted(per_label.items())),
        "total": total,
        "single_total": counts["single"],
        "multi_total": counts["multi"],
    }


def markdown(report):
    m = report["metrics"]
    if m is None:
        return (
            "# CORE-02 — gold v1.1\n\n"
            f"Status: {report['status']}; model: `{MODEL}`.\n\n"
            "No records evaluated. Accuracy, confusion matrix, precision/recall, slots "
            "and clarification quality were not measured.\n\n"
            f"Usage cost: {report['cost_usd']} USD; working budget: 0.95 USD.\n"
            "Set OPENROUTER_API_KEY locally and rerun the documented command.\n"
        )
    lines = [
        "# CORE-02 — gold v1.1",
        "",
        f"Status: {report['status']}",
        f"Model: `{MODEL}`; threshold: {report['threshold']}",
        f"Completed: {len(report['results'])}/{m['total']}; errors: {report['errors']}",
        f"Cost (usage): {report['cost_usd']} USD; eval budget: {EVAL_LIMIT} USD",
        "",
        f"Exact-set accuracy: {m['accuracy']:.2%}; single: {m['single_accuracy']:.2%}; "
        f"multi: {m['multi_accuracy']:.2%}",
        f"Slots exact match: {m['slot_exact_match']:.2%}; "
        f"clarification agreement: {m['clarification_accuracy']:.2%}",
        "",
        "Missing/error records remain in all denominators. No few-shot gold examples.",
        "Confidence is model self-assessment. Clarification agreement checks whether the",
        "dialog should ask; it does not assess natural-language question quality.",
        "",
        "## Single-intent confusion matrix (rows gold, columns predicted)",
        "",
    ]
    columns = sorted({c for row in m["confusion_matrix"].values() for c in row})
    lines += ["| gold | " + " | ".join(columns) + " |", "|---|" + "---:|" * len(columns)]
    for gold, row in m["confusion_matrix"].items():
        lines.append("| " + gold + " | " + " | ".join(str(row[c]) for c in columns) + " |")
    lines += [
        "",
        "Per-label precision/recall, multi predictions, row errors and hashes: JSON.",
        "",
        "Limitations: synthetic single-turn gold; no history, ASR audio, or real users.",
    ]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "reports/decisions-v1.1.json")
    # Fixed ledger for this task, intentionally independent of output filename.
    args = parser.parse_args()
    dataset = HERE / "test-v1.yaml"
    with dataset.open(encoding="utf-8") as stream:
        rows = yaml.load(stream, Loader=VALIDATOR["UniqueLoader"])  # noqa: S506
    errors, _, _ = VALIDATOR["validate"](
        rows, (HERE.parents[1] / "docs/intents.md").read_text(encoding="utf-8")
    )
    if (
        errors
        or len(rows) != 160
        or sum(isinstance(r["expected_intent"], str) for r in rows) != 150
    ):
        print("Invalid gold v1.1; no paid requests")
        return 1
    settings = Settings()
    report = {
        "dataset_version": "1.1",
        "dataset_sha256": hashlib.sha256(dataset.read_bytes()).hexdigest(),
        "prompt_schema_sha256": hashlib.sha256(PROMPT.encode()).hexdigest(),
        "model": MODEL,
        "threshold": settings.classifier_threshold,
        "budget_usd": str(EVAL_LIMIT),
        "prior_unknown_cost_reserve_usd": str(PRIOR_UNKNOWN_RESERVE),
        "cost_usd": "0",
        "status": "blocked_missing_key",
        "errors": 0,
        "results": [],
    }
    results = report["results"]
    ledger = None
    preserve_existing = False
    try:
        ledger = BudgetLedger(HERE / "reports/decisions-budget.json", EVAL_LIMIT)
        report["cost_usd"] = str(ledger.spent)
        if any(e["state"] != "unbilled" for e in ledger.entries):
            # No automatic replay/resume: a request may have completed just before
            # the report checkpoint. Retain report and ledger for manual reconciliation.
            report["status"] = "stopped_existing_ledger"
            preserve_existing = True
        elif settings.openrouter_api_key.get_secret_value().strip():
            # Eval timeout deliberately separate from online 2 s latency budget;
            # provider latency does not turn an accuracy benchmark into timeout rate.
            classifier = DecisionsClassifier(
                DecisionsClient(
                    settings.openrouter_api_key.get_secret_value(),
                    CRITERIA,
                    timeout=30,
                    budget=ledger,
                ),
                threshold=settings.classifier_threshold,
            )
            report["status"] = "running"
            for row in rows:
                result = {"id": row["id"], "intents": [], "slots": None, "error": None}
                try:
                    prediction = classifier.classify(row["text"])
                    if prediction.confidence == 0 and prediction.cost_usd is None:
                        result["error"] = "decision model failed"  # nie jest trafieniem „unclear”
                    result.update(
                        intents=[] if result["error"] else list(prediction.intents),
                        slots=prediction.slots,
                        clarify=prediction.clarification_needed,
                        effective_intent=prediction.intent,
                        confidence=prediction.confidence,
                    )
                except OpenRouterError as error:
                    result["error"] = str(error)  # local sanitized error, never provider body
                # Provider failures become "unclear" in the classifier; the ledger tells them apart.
                unsettled = ledger.entries and ledger.entries[-1]["state"] != "settled"
                if result["error"] is not None:
                    report["errors"] += 1
                    # Uncertain spend is terminal. Settled invalid model data stays
                    # as a failed row, permitting the rest of the same evaluation.
                    if unsettled:
                        report["status"] = "stopped_unknown_cost"
                results.append(result)
                report["cost_usd"] = str(ledger.spent)
                report["metrics"] = metrics(rows, results)
                save_json(args.output, report)
                if report["status"] != "running":
                    break
            else:
                report["status"] = "complete"
    except BudgetError:
        report["status"] = "stopped_budget_guard"
    finally:
        if ledger is not None:
            report["cost_usd"] = str(ledger.spent)
            report["reserved_unknown_usd"] = str(
                sum(
                    (Decimal(e["reserved"]) for e in ledger.entries if e["state"] == "reserved"),
                    Decimal(0),
                )
            )
        report["metrics"] = metrics(rows, results) if results else None
        report["task_cost_upper_bound_usd"] = str(
            PRIOR_UNKNOWN_RESERVE
            + Decimal(report["cost_usd"])
            + Decimal(report.get("reserved_unknown_usd", "0"))
        )
        try:
            if ledger is not None and not preserve_existing:
                save_json(args.output, report)
                args.output.with_suffix(".md").write_text(markdown(report), encoding="utf-8")
        finally:
            if ledger is not None:
                ledger.close()
    print(f"Eval: {report['status']}; rows {len(results)}/160; usage USD {report['cost_usd']}")
    return 0 if report["status"] == "complete" else 2


if __name__ == "__main__":
    raise SystemExit(main())
