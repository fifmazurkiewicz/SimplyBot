"""EVAL-04: simulation pass/fail attaches to its trace; no keys means no export."""

import asyncio
import json
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from bot_core.classifier import Classification, StubClassifier
from bot_core.config import Settings
from bot_core.llm_classifier import PROMPT
from bot_core.main import create_app
from bot_core.tracing import LangfuseTracer, NullTracer, create_tracer
from eval_simulator.budget import CostBudget
from eval_simulator.caller import Move
from eval_simulator.runner import run_scenario
from eval_simulator.scenarios import load_scenario


class EscalatingClassifier:
    def classify(self, text: str) -> Classification:
        return Classification("fraud_report", "escalation")


class FixedCaller:
    def __init__(self, status: str) -> None:
        self.status = status

    def next_utterance(self, scenario: object, transcript: object) -> Move:
        return Move("Dziękuję", "goal_met" if self.status == "pass" else "give_up")


@pytest.mark.parametrize(
    "scenario_id,outcome,http_status,expected_score",
    [
        ("SC-03", "pass", 207, 1.0),
        ("SC-03", "fail", 207, 0.0),
        ("SC-03", "pass", 500, 1.0),
        ("SC-04", "escalated", 207, 1.0),
    ],
)
def test_simulation_exports_pass_fail_score_to_its_conversation(
    tmp_path: Path, scenario_id: str, outcome: str, http_status: int, expected_score: float
) -> None:
    requests: list[httpx.Request] = []

    def capture(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(http_status, json={"successes": [], "errors": []})

    settings = Settings(
        _env_file=None,
        environment="test",
        knowledge_client="fake",
        classifier_backend="stub",
        accounts_db_path=str(tmp_path / "accounts.sqlite"),
        LANGFUSE_PUBLIC_KEY="pk-lf-synthetic-public",
        LANGFUSE_SECRET_KEY="sk-lf-synthetic-secret",
        LANGFUSE_HOST="https://cloud.langfuse.com",
    )
    tracer = create_tracer(settings, PROMPT, transport=httpx.MockTransport(capture))
    assert isinstance(tracer, LangfuseTracer)
    classifier = EscalatingClassifier() if outcome == "escalated" else StubClassifier()
    app = create_app(settings, classifier=classifier, tracer=tracer)
    result = asyncio.run(
        run_scenario(app, load_scenario(scenario_id), FixedCaller(outcome), CostBudget(Decimal(1)))
    )
    # run_scenario must drain the queue before the short-lived CLI can exit.
    events = [event for request in requests for event in json.loads(request.content)["batch"]]
    trace = next(event["body"] for event in events if event["type"] == "trace-create")
    scores = [event["body"] for event in events if event["type"] == "score-create"]
    assert result.as_expected == bool(expected_score)
    assert [(score["traceId"], score["name"], score["value"]) for score in scores] == [
        (trace["id"], "simulation_pass", expected_score)
    ]
    assert "comment" not in scores[0]  # no transcript/provider errors in score payload


@pytest.mark.parametrize(
    "public,secret", [("", ""), ("pk-lf-synthetic", ""), ("", "sk-lf-synthetic")]
)
def test_simulation_without_langfuse_keys_is_noop(tmp_path: Path, public: str, secret: str) -> None:
    requests: list[httpx.Request] = []

    def capture(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(207, json={"successes": [], "errors": []})

    settings = Settings(
        _env_file=None,
        environment="test",
        knowledge_client="fake",
        classifier_backend="stub",
        accounts_db_path=str(tmp_path / "accounts.sqlite"),
        LANGFUSE_PUBLIC_KEY=public,
        LANGFUSE_SECRET_KEY=secret,
    )
    tracer = create_tracer(settings, PROMPT, transport=httpx.MockTransport(capture))
    assert type(tracer) is NullTracer
    app = create_app(settings, classifier=StubClassifier(), tracer=tracer)
    result = asyncio.run(
        run_scenario(app, load_scenario("SC-03"), FixedCaller("pass"), CostBudget(Decimal(1)))
    )
    assert result.as_expected and result.turns == 1
    assert requests == []
