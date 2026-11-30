import asyncio
import json
import subprocess
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import pytest
from bot_core.classifier import Classification, IntentClassifier, Route, StubClassifier
from bot_core.config import Settings
from bot_core.main import create_app
from bot_core.openrouter import OpenRouterClient, OpenRouterError
from eval_simulator.budget import BudgetExceeded, CostBudget
from eval_simulator.caller import PROMPT, LLMCaller, Move
from eval_simulator.runner import Result, parse_sse, report_json, report_markdown, run_scenario
from eval_simulator.scenarios import (
    EXPECTED,
    Scenario,
    load_scenario,
    load_scenarios,
    parse_scenario,
)


def go(*args: Any, **kwargs: Any) -> Result:
    return asyncio.run(run_scenario(*args, **kwargs))


@pytest.fixture(autouse=True)
def forbid_live_http(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*args: object, **kwargs: object) -> httpx.Response:
        raise AssertionError("Live HTTP forbidden in tests; inject MockTransport")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", forbidden)


class ScriptedClassifier:
    def __init__(self, route: Route = "meta", intent: str = "unclear") -> None:
        self.route, self.intent = route, intent

    def classify(self, text: str) -> Classification:
        return Classification(intent=self.intent, route=self.route)


class ScriptedCaller:
    def __init__(self, moves: list[Move]) -> None:
        self.moves = moves
        self.seen: list[list[tuple[str, str]]] = []

    def next_utterance(self, scenario: object, transcript: list[tuple[str, str]]) -> Move:
        self.seen.append(list(transcript))
        return self.moves.pop(0)


def make_app(classifier: IntentClassifier, tmp_path: Path) -> object:
    return create_app(
        Settings(
            environment="test",
            knowledge_client="fake",
            classifier_backend="stub",
            accounts_db_path=str(tmp_path / "accounts.sqlite"),
        ),
        classifier=classifier,
    )


def sc(scenario_id: str = "SC-01") -> Scenario:
    return next(s for s in load_scenarios() if s.scenario_id == scenario_id)


def completion(arguments: dict[str, object] | str, cost: object = 0.001) -> httpx.Response:
    args = arguments if isinstance(arguments, str) else json.dumps(arguments)
    return httpx.Response(
        200,
        json={
            "choices": [
                {
                    "finish_reason": "tool_calls",
                    "message": {
                        "tool_calls": [
                            {
                                "type": "function",
                                "function": {"name": "classify_intents", "arguments": args},
                            }
                        ]
                    },
                }
            ],
            "usage": {"cost": cost},
        },
    )


# --- scenariusze ---------------------------------------------------------------------------


def test_all_scenarios_load_with_opening_goal_and_expected_outcome() -> None:
    scenarios = load_scenarios()
    assert [s.scenario_id for s in scenarios] == list(EXPECTED)
    assert scenarios[0].opening == "Zgubiłam kartę, proszę ją zastrzec"
    assert all(s.persona and s.goal for s in scenarios)
    assert {s.scenario_id: s.expected for s in scenarios}["SC-04"] == "escalated"
    assert {s.scenario_id: s.expected for s in scenarios}["SC-06"] == "goal_achieved"


def test_load_scenario_sc03_fees() -> None:
    scenario = load_scenario("SC-03")
    assert scenario.scenario_id == "SC-03"
    assert "bankomatu" in scenario.opening.lower()
    assert scenario.expected == "goal_achieved"


def test_load_scenario_sc01_lost_card() -> None:
    scenario = load_scenario("SC-01")
    assert scenario.scenario_id == "SC-01"
    assert "kartę" in scenario.opening.lower() or "karte" in scenario.opening.lower()
    assert scenario.expected == "goal_achieved"


def test_load_scenario_sc02_login() -> None:
    scenario = load_scenario("SC-02")
    assert scenario.scenario_id == "SC-02"
    assert "aplikacji" in scenario.opening.lower()
    assert scenario.expected == "goal_achieved"


def test_load_scenario_sc04_fraud() -> None:
    scenario = load_scenario("SC-04")
    assert scenario.scenario_id == "SC-04"
    assert "bank" in scenario.opening.lower()
    assert scenario.expected == "escalated"


def test_load_scenario_sc05_unclear() -> None:
    scenario = load_scenario("SC-05")
    assert scenario.scenario_id == "SC-05"
    assert "kartkonnie" in scenario.opening.lower()
    assert scenario.expected == "escalated"


def test_load_scenario_sc06_balance() -> None:
    scenario = load_scenario("SC-06")
    assert scenario.scenario_id == "SC-06"
    assert "koncie" in scenario.opening.lower()
    assert scenario.expected == "goal_achieved"


def _assert_report_score_and_reason(result: Result, *, score: float) -> None:
    """F17 / EVAL-02: lokalny raport JSON/MD ma score pass/fail + niepusty powód."""
    assert result.reason.strip()
    report = report_json([result], CostBudget(Decimal("0.3")), "stub")
    row = report["results"][0]
    assert row["as_expected"] is bool(score)
    assert row["score"] == score
    assert row["reason"] == result.reason
    md = report_markdown([result], CostBudget(Decimal("0.3")), "stub")
    assert f"| {score:.1f} |" in md
    assert result.reason in md


def _assert_thin_text_pass(result: Result, *, opening_needle: str) -> None:
    assert result.outcome == "goal_achieved"
    assert result.as_expected is True
    assert result.turns >= 1
    roles = [t["role"] for t in result.transcript]
    assert roles[:3] == ["bot", "caller", "bot"]
    assert opening_needle in result.transcript[1]["text"].lower()
    assert result.transcript[2]["text"].strip()  # odpowiedź bota (tekst, nie głos)
    _assert_report_score_and_reason(result, score=1.0)
    report = report_json([result], CostBudget(Decimal("0.3")), "stub")
    assert report["results"][0]["outcome"] == "goal_achieved"


def _assert_thin_escalation_pass(result: Result, *, opening_needle: str) -> None:
    assert result.outcome == "escalated"
    assert result.as_expected is True
    assert result.turns >= 1
    roles = [t["role"] for t in result.transcript]
    assert roles[:3] == ["bot", "caller", "bot"]
    assert opening_needle in result.transcript[1]["text"].lower()
    assert result.transcript[2]["text"].strip()
    _assert_report_score_and_reason(result, score=1.0)
    report = report_json([result], CostBudget(Decimal("0.3")), "stub")
    assert report["results"][0]["outcome"] == "escalated"


def test_sc03_thin_text_vertical_pass_fail(tmp_path: Path) -> None:
    """F4 / EVAL-02: 1 scenariusz tekstowy (SC-03) offline → pass/fail."""
    caller = ScriptedCaller([Move("Dziękuję, to wszystko", "goal_met")])
    result = go(
        make_app(StubClassifier(), tmp_path),
        load_scenario("SC-03"),
        caller,
        CostBudget(Decimal(1)),
    )
    _assert_thin_text_pass(result, opening_needle="bankomatu")


def test_sc01_thin_text_vertical_pass_fail(tmp_path: Path) -> None:
    """F6 / EVAL-02: kolejny scenariusz tekstowy (SC-01) offline → pass/fail."""
    caller = ScriptedCaller([Move("Dziękuję, to wszystko", "goal_met")])
    result = go(
        make_app(StubClassifier(), tmp_path),
        load_scenario("SC-01"),
        caller,
        CostBudget(Decimal(1)),
    )
    _assert_thin_text_pass(result, opening_needle="kart")


def test_sc02_thin_text_vertical_pass_fail(tmp_path: Path) -> None:
    """F7 / EVAL-02: kolejny scenariusz tekstowy (SC-02) offline → pass/fail."""
    caller = ScriptedCaller([Move("Dziękuję, to wszystko", "goal_met")])
    result = go(
        make_app(StubClassifier(), tmp_path),
        load_scenario("SC-02"),
        caller,
        CostBudget(Decimal(1)),
    )
    _assert_thin_text_pass(result, opening_needle="aplikacji")


def test_sc04_thin_text_vertical_pass_fail(tmp_path: Path) -> None:
    """F8 / EVAL-02: SC-04 (fraud) offline → pass gdy bot kończy eskalacją."""
    result = go(
        make_app(ScriptedClassifier("escalation", "fraud_report"), tmp_path),
        load_scenario("SC-04"),
        ScriptedCaller([]),
        CostBudget(Decimal(1)),
    )
    _assert_thin_escalation_pass(result, opening_needle="bank")


def test_sc05_thin_text_vertical_pass_fail(tmp_path: Path) -> None:
    """F9 / EVAL-02: SC-05 (unclear) offline → pass gdy bot kończy eskalacją."""
    result = go(
        make_app(ScriptedClassifier("escalation", "misunderstanding"), tmp_path),
        load_scenario("SC-05"),
        ScriptedCaller([]),
        CostBudget(Decimal(1)),
    )
    _assert_thin_escalation_pass(result, opening_needle="kartkonnie")


def test_sc06_thin_text_vertical_pass_fail(tmp_path: Path) -> None:
    """F11 / EVAL-02: SC-06 (saldo) offline → pass/fail."""
    caller = ScriptedCaller([Move("Dziękuję, to wszystko", "goal_met")])
    result = go(
        make_app(StubClassifier(), tmp_path),
        load_scenario("SC-06"),
        caller,
        CostBudget(Decimal(1)),
    )
    _assert_thin_text_pass(result, opening_needle="koncie")


def test_unknown_or_incomplete_scenario_is_rejected() -> None:
    with pytest.raises(ValueError):
        parse_scenario("# SC-01 — x\n\nbrak pól")


def test_caller_prompt_hides_expected_bot_behavior() -> None:
    llm_requests: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        llm_requests.append(json.loads(request.content))
        return completion({"say": "Tak", "status": "continue"})

    caller = LLMCaller(OpenRouterClient("k", transport=httpx.MockTransport(handler)))
    caller.next_utterance(sc("SC-01"), [("bot", "Dzień dobry")])
    system = json.dumps(llm_requests[0]["messages"], ensure_ascii=False)
    assert "Lena" in system and "trwale zastrzec" in system
    for leaked in ("block_card", "prepare", "confirmation_id", "Przebieg oczekiwany"):
        assert leaked not in system
    assert "{persona}" in PROMPT  # szablon, nie wartość


# --- rozmówca LLM --------------------------------------------------------------------------


def test_llm_caller_returns_move_and_accumulates_usage_cost() -> None:
    client = OpenRouterClient(
        "k",
        transport=httpx.MockTransport(
            lambda r: completion({"say": " Debetową ", "status": "continue"}, cost=0.002)
        ),
    )
    caller = LLMCaller(client)
    assert caller.next_utterance(sc(), []) == Move("Debetową", "continue")
    assert caller.cost_usd == Decimal("0.002")


@pytest.mark.parametrize(
    "bad",
    [
        {"say": "", "status": "continue"},
        {"say": "x", "status": "win"},
        {"say": 1, "status": "continue"},
        "[]",
    ],
)
def test_llm_caller_rejects_malformed_output(bad: dict[str, object] | str) -> None:
    client = OpenRouterClient("k", transport=httpx.MockTransport(lambda r: completion(bad)))
    with pytest.raises(OpenRouterError):
        LLMCaller(client).next_utterance(sc(), [])


# --- budżet --------------------------------------------------------------------------------


def test_budget_refuses_request_that_could_exceed_limit_and_is_a_provider_error() -> None:
    budget = CostBudget(Decimal("0.01"))
    budget.reserve(Decimal("0.004"))
    budget.settle(Decimal("0.004"))
    with pytest.raises(BudgetExceeded) as info:
        budget.reserve(Decimal("0.007"))
    assert isinstance(info.value, OpenRouterError)


def test_missing_usage_cost_stops_a_budgeted_run() -> None:
    budget = CostBudget(Decimal("1"))
    client = OpenRouterClient(
        "k",
        budget=budget,
        transport=httpx.MockTransport(
            lambda r: completion({"say": "a", "status": "continue"}, cost=None)
        ),
    )
    with pytest.raises(OpenRouterError):
        LLMCaller(client).next_utterance(sc(), [])


# --- przebieg ------------------------------------------------------------------------------


def test_parse_sse_reads_events_and_json_payloads() -> None:
    body = 'event: sentence\ndata: {"text": "Cześć"}\n\nevent: final\ndata: {"route": "meta"}\n\n'
    assert parse_sse(body) == [("sentence", {"text": "Cześć"}), ("final", {"route": "meta"})]


def test_goal_met_is_recorded_with_transcript_and_unverified_flag(tmp_path: Path) -> None:
    caller = ScriptedCaller([Move("Dziękuję, to wszystko", "goal_met")])
    result = go(make_app(ScriptedClassifier(), tmp_path), sc(), caller, CostBudget(Decimal(1)))
    assert (result.outcome, result.verified, result.turns) == ("goal_achieved", False, 1)
    assert [t["role"] for t in result.transcript] == ["bot", "caller", "bot", "caller"]
    assert result.transcript[1]["text"] == sc().opening
    assert result.as_expected


def test_escalation_route_ends_run_as_escalated(tmp_path: Path) -> None:
    app = make_app(ScriptedClassifier("escalation", "human_agent"), tmp_path)
    result = go(app, sc("SC-04"), ScriptedCaller([]), CostBudget(Decimal(1)))
    assert result.outcome == "escalated" and result.as_expected


def test_give_up_and_turn_limit_are_failures_with_reason(tmp_path: Path) -> None:
    # knowledge (nie unclear): CORE-09 nie eskaluje po 2× niezrozumieniu przed limitem tur.
    app = make_app(ScriptedClassifier("knowledge", "fees_question"), tmp_path)
    gave_up = go(
        app,
        sc(),
        ScriptedCaller([Move("a", "continue"), Move("b", "give_up")]),
        CostBudget(Decimal(1)),
    )
    assert (gave_up.outcome, gave_up.reason, gave_up.turns) == ("failed", "caller gave up", 2)
    _assert_report_score_and_reason(gave_up, score=0.0)
    caller = ScriptedCaller([Move("x", "continue")] * 3)
    limited = go(app, sc(), caller, CostBudget(Decimal(1)), max_turns=3)
    assert (limited.outcome, limited.turns) == ("failed", 3)
    assert "turn limit 3" in limited.reason
    _assert_report_score_and_reason(limited, score=0.0)


def test_bot_ending_conversation_without_escalation_is_failure(tmp_path: Path) -> None:
    app = make_app(ScriptedClassifier("meta", "goodbye"), tmp_path)
    result = go(app, sc(), ScriptedCaller([]), CostBudget(Decimal(1)))
    assert result.outcome == "failed" and "ended" in result.reason


def test_exhausted_budget_stops_before_any_turn(tmp_path: Path) -> None:
    budget = CostBudget(Decimal("0.01"))
    budget.settle(Decimal("0.01"))
    result = go(make_app(ScriptedClassifier(), tmp_path), sc(), ScriptedCaller([]), budget)
    assert (result.outcome, result.turns, result.reason) == ("failed", 0, "budget exhausted")


def test_provider_error_in_caller_fails_scenario_without_crashing(tmp_path: Path) -> None:
    class Broken:
        def next_utterance(self, scenario: object, transcript: object) -> Move:
            raise OpenRouterError("OpenRouter HTTP 500; tags=")

    result = go(make_app(ScriptedClassifier(), tmp_path), sc(), Broken(), CostBudget(Decimal(1)))
    assert result.outcome == "failed" and "provider error" in result.reason


def test_report_lists_every_scenario_and_never_a_key(tmp_path: Path) -> None:
    result = go(
        make_app(ScriptedClassifier(), tmp_path),
        sc(),
        ScriptedCaller([Move("ok", "goal_met")]),
        CostBudget(Decimal(1)),
    )
    text = report_markdown([result], CostBudget(Decimal("0.3")), "m")
    assert "SC-01" in text and "Bearer" not in text and "sk-" not in text


def test_cli_sc03_stub_exits_zero() -> None:
    """F10 / EVAL-02: CLI `--scenario SC-03 --stub` → exit 0 (ten sam kontrakt co w CI)."""
    completed = subprocess.run(  # noqa: S603 — lokalny interpreter, stałe argv
        [
            sys.executable,
            "-m",
            "eval_simulator",
            "--scenario",
            "SC-03",
            "--stub",
            "--name",
            "pytest-sc03-cli",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr or completed.stdout
    assert "SC-03=pass" in completed.stdout
    report_path = Path(__file__).resolve().parents[1] / "reports" / "pytest-sc03-cli.json"
    row = json.loads(report_path.read_text(encoding="utf-8"))["results"][0]
    assert row["score"] == 1.0
    assert row["as_expected"] is True
    assert row["reason"].strip()
    md = (report_path.with_suffix(".md")).read_text(encoding="utf-8")
    assert "| 1.0 |" in md and row["reason"] in md
