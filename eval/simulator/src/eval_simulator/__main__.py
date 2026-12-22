"""EVAL-02: domyślnie offline; `--llm` uruchamia płatny przebieg z limitem."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import tempfile
from decimal import Decimal
from pathlib import Path

from bot_core.answer import KnowledgeAnswerer
from bot_core.classifier import Classification, IntentClassifier, StubClassifier
from bot_core.config import Settings
from bot_core.decisions import DecisionsClient
from bot_core.intent_classifier import CRITERIA, DecisionsClassifier
from bot_core.main import create_app
from bot_core.openrouter import MODEL, OpenRouterClient

from eval_simulator.budget import CostBudget
from eval_simulator.caller import Caller, LLMCaller, Move
from eval_simulator.metrics import summarize_report_file, write_metrics_summary
from eval_simulator.runner import MAX_TURNS, report_json, report_markdown, run_scenario
from eval_simulator.scenarios import Scenario, load_scenario, load_scenarios

REPORTS = Path(__file__).resolve().parents[2] / "reports"


class ThinStubCaller:
    """Offline: po odpowiedzi bota zgłasza goal_met (cienki pion, bez LLM)."""

    def next_utterance(self, scenario: Scenario, transcript: list[tuple[str, str]]) -> Move:
        _ = scenario, transcript
        return Move("Dziękuję, to wszystko", "goal_met")


class EscalationStubClassifier:
    """Offline SC-04/05: pierwsza tura → route=escalation (oczekiwany wynik)."""

    def __init__(self, intent: str = "fraud_report") -> None:
        self._intent = intent

    def classify(self, text: str) -> Classification:
        _ = text
        return Classification(intent=self._intent, route="escalation")


def _stub_classifier(scenario: Scenario) -> IntentClassifier:
    # goal_achieved: StubClassifier + goal_met; escalated: bot kończy trasą escalation.
    if scenario.expected == "escalated":
        intent = "misunderstanding" if scenario.scenario_id == "SC-05" else "fraud_report"
        return EscalationStubClassifier(intent)
    return StubClassifier()


async def main_async(
    limit: Decimal,
    max_turns: int,
    name: str,
    scenario_id: str | None,
    stub: bool,
    metrics: bool,
) -> int:
    budget = CostBudget(limit)
    if max_turns < 1:
        raise ValueError("max_turns must be positive")
    if not name or Path(name).name != name or name in (".", ".."):
        raise ValueError("name must be a filename")
    tmp = tempfile.TemporaryDirectory()
    # Synthetic runs never inherit live bank, Ragger, accounts, bootstrap or monitoring.
    settings = Settings(
        _env_file=None,
        environment="test",
        knowledge_client="fake",
        classifier_backend="stub",
        accounts_db_path=str(Path(tmp.name) / "accounts.sqlite"),
        mock_bank_url="",
        session_cookie_secure=False,
        admin_login="",
        admin_password="",
        bootstrap_admin_login="",
        bootstrap_admin_password_hash="",
        timeout_first_sentence_s=65,
    )
    caller: Caller
    answerer = None
    if stub:
        caller = ThinStubCaller()
        model = "stub"

        def classifier_for(scenario: Scenario) -> IntentClassifier:
            return _stub_classifier(scenario)
    else:
        key = os.environ.get("OPENROUTER_API_KEY", "").strip()
        if not key:
            tmp.cleanup()
            print("Brak OPENROUTER_API_KEY (ustaw lokalnie w środowisku) albo użyj --stub.")
            return 2
        client = OpenRouterClient(key, timeout=30, budget=budget)
        paid_classifier: IntentClassifier = DecisionsClassifier(
            DecisionsClient(key, CRITERIA, timeout=30, budget=budget),
            threshold=settings.classifier_threshold,
        )
        caller = LLMCaller(client)
        answerer = KnowledgeAnswerer(client)
        model = MODEL

        def classifier_for(scenario: Scenario) -> IntentClassifier:
            _ = scenario
            return paid_classifier

    try:
        scenarios = [load_scenario(scenario_id)] if scenario_id else load_scenarios()
        results = []
        for scenario in scenarios:
            app = create_app(settings, classifier=classifier_for(scenario), answerer=answerer)
            results.append(await run_scenario(app, scenario, caller, budget, max_turns=max_turns))

        REPORTS.mkdir(exist_ok=True)
        report_path = REPORTS / f"{name}.json"
        report_path.write_text(
            json.dumps(report_json(results, budget, model), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        (REPORTS / f"{name}.md").write_text(
            report_markdown(results, budget, model), encoding="utf-8"
        )
        if metrics:
            metrics_summary = summarize_report_file(report_path)
            json_path, _md_path = write_metrics_summary(report_path, metrics_summary)
            print(
                f"metrics={json_path.name} "
                f"task_success_rate={metrics_summary['task_success_rate']} "
                f"pass={metrics_summary['pass_count']} fail={metrics_summary['fail_count']}"
            )
        summary = ", ".join(
            f"{r.scenario_id}={'pass' if r.as_expected else 'fail'}({r.outcome})" for r in results
        )
        print(f"spent={budget.spent} USD; {summary}")
        return 0 if all(r.as_expected for r in results) else 1
    finally:
        tmp.cleanup()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit-usd", type=Decimal, default=Decimal("0.30"))
    parser.add_argument("--max-turns", type=int, default=MAX_TURNS)
    parser.add_argument("--name", default="eval-02-run")
    parser.add_argument(
        "--scenario",
        default=None,
        help="Jeden scenariusz, np. SC-01…SC-06 (domyślnie wszystkie).",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--llm", action="store_true", help="Płatny LLM: jawne włączenie.")
    mode.add_argument(
        "--stub",
        action="store_true",
        help="Bez OpenRouter: stub klasyfikatora + skryptowy rozmówca (offline).",
    )
    parser.add_argument(
        "--metrics",
        action="store_true",
        help="EVAL-03 thin: zapisz {name}.metrics.json/md obok raportu (task_success_rate).",
    )
    parser.add_argument(
        "--summarize-report",
        type=Path,
        default=None,
        help="EVAL-03 thin: tylko agreguj istniejący raport EVAL-02 JSON (bez przebiegu).",
    )
    args = parser.parse_args()
    if args.summarize_report is not None:
        summary = summarize_report_file(args.summarize_report)
        json_path, md_path = write_metrics_summary(args.summarize_report, summary)
        print(
            f"wrote {json_path} {md_path}; "
            f"task_success_rate={summary['task_success_rate']} "
            f"pass={summary['pass_count']} fail={summary['fail_count']}"
        )
        return 0
    return asyncio.run(
        main_async(
            args.limit_usd,
            args.max_turns,
            args.name,
            args.scenario,
            args.stub or not (args.llm or os.environ.get("EVAL_SIMULATOR_LLM") == "1"),
            args.metrics,
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
