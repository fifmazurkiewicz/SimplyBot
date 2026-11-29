"""`uv run python -m eval_simulator` — prawdziwy przebieg 5 scenariuszy (płatny, z limitem)."""

import argparse
import asyncio
import json
from decimal import Decimal
from pathlib import Path

from bot_core.config import Settings
from bot_core.llm_classifier import LLMClassifier
from bot_core.main import create_app
from bot_core.openrouter import MODEL, OpenRouterClient

from eval_simulator.budget import CostBudget
from eval_simulator.caller import LLMCaller
from eval_simulator.runner import MAX_TURNS, report_json, report_markdown, run_scenario
from eval_simulator.scenarios import load_scenarios

REPORTS = Path(__file__).resolve().parents[2] / "reports"


async def main_async(limit: Decimal, max_turns: int, name: str) -> int:
    settings = Settings()
    key = settings.openrouter_api_key.get_secret_value().strip()
    if not key:
        print("Brak OPENROUTER_API_KEY (ustaw lokalnie w .env).")
        return 2
    budget = CostBudget(limit)
    classifier = LLMClassifier(
        OpenRouterClient(key, timeout=30, budget=budget), threshold=settings.classifier_threshold
    )
    caller = LLMCaller(OpenRouterClient(key, timeout=30, budget=budget))
    results = []
    for scenario in load_scenarios():
        # Świeża aplikacja = świeży magazyn rozmów; klasyfikator i budżet wspólne.
        app = create_app(settings, classifier=classifier)
        results.append(await run_scenario(app, scenario, caller, budget, max_turns=max_turns))
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / f"{name}.json").write_text(
        json.dumps(report_json(results, budget, MODEL), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (REPORTS / f"{name}.md").write_text(report_markdown(results, budget, MODEL), encoding="utf-8")
    print(
        f"spent={budget.spent} USD; " + ", ".join(f"{r.scenario_id}={r.outcome}" for r in results)
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit-usd", type=Decimal, default=Decimal("0.30"))
    parser.add_argument("--max-turns", type=int, default=MAX_TURNS)
    parser.add_argument("--name", default="eval-02-run")
    args = parser.parse_args()
    return asyncio.run(main_async(args.limit_usd, args.max_turns, args.name))


if __name__ == "__main__":
    raise SystemExit(main())
