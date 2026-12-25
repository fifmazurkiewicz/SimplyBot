"""Approved EVAL-02 contract: opt-in, real caller loop, shared spend guard, offline."""

import asyncio
import json
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from bot_core.decisions import DecisionsClient
from bot_core.openrouter import OpenRouterClient
from eval_simulator import __main__ as cli
from eval_simulator.budget import BudgetExceeded, CostBudget


def response(arguments: dict[str, object], tool: str, cost: object = "0.001") -> httpx.Response:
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
                                "function": {"name": tool, "arguments": json.dumps(arguments)},
                            }
                        ]
                    },
                }
            ],
            "usage": {"cost": cost},
        },
    )


def test_cli_defaults_to_stub_without_opt_in(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("EVAL_SIMULATOR_LLM", raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "synthetic-unused-key")
    run = subprocess.run(  # noqa: S603
        [
            sys.executable,
            "-m",
            "eval_simulator",
            "--scenario",
            "SC-03",
            "--name",
            "default-offline",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert run.returncode == 0, run.stderr or run.stdout
    report = json.loads((cli.REPORTS / "default-offline.json").read_text())
    assert report["model"] == "stub"
    assert report["spent_usd"] == "0"


@pytest.mark.parametrize("limit", ["NaN", "Infinity", "-1", "0"])
def test_budget_rejects_nonfinite_or_nonpositive_limit(limit: str) -> None:
    with pytest.raises(ValueError):
        CostBudget(Decimal(limit))


def test_unsettled_request_blocks_followup_spend() -> None:
    budget = CostBudget(Decimal("1"))
    budget.reserve(Decimal("0.01"))
    assert budget.exhausted
    with pytest.raises(BudgetExceeded):
        budget.reserve(Decimal("0.01"))


@pytest.mark.parametrize("failure", ["missing-cost", "http-error", "timeout", "malformed"])
def test_llm_run_reports_failure_without_retry(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    calls = 0
    decision_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls, decision_calls
        calls += 1
        decision_calls += request.url.path.endswith("/decisions")
        if failure == "timeout":
            raise httpx.ReadTimeout("synthetic private provider detail")
        if failure == "http-error":
            return httpx.Response(500, text="synthetic private provider detail")
        return response(
            {"say": "ok", "status": "goal_met"} if failure == "missing-cost" else {},
            "classify_intents",
            None if failure == "missing-cost" else "0.001",
        )

    def client(key: str, **kwargs: object) -> OpenRouterClient:
        return OpenRouterClient(
            key,
            budget=kwargs["budget"],  # type: ignore[arg-type]
            transport=httpx.MockTransport(handler),
        )

    def decider(key: str, criteria: dict[str, str], **kwargs: object) -> DecisionsClient:
        return DecisionsClient(
            key,
            criteria,
            budget=kwargs["budget"],  # type: ignore[arg-type]
            transport=httpx.MockTransport(handler),
        )

    monkeypatch.setenv("OPENROUTER_API_KEY", "synthetic-test-key")
    monkeypatch.setattr(cli, "DecisionsClient", decider)
    monkeypatch.setattr(cli, "OpenRouterClient", client)
    monkeypatch.setattr(cli, "REPORTS", tmp_path)
    code = asyncio.run(cli.main_async(Decimal("0.1"), 2, "failure", "SC-03", False, False))
    report = json.loads((tmp_path / "failure.json").read_text())
    assert code == 1
    assert report["results"][0]["outcome"] == "failed"
    assert "synthetic private provider detail" not in json.dumps(report)
    # Model decyzyjny jest wołany raz, bez ponowień, przy każdej awarii.
    assert decision_calls == 1
    # Rozliczona, ale błędna decyzja nie kończy tury (D-133): bot idzie ścieżką wiedzy
    # (przepisanie pytania), więc oprócz decyzji są dwa wywołania: bot i rozmówca (D-132: 2).
    assert calls == (3 if failure == "malformed" else 1)


def test_llm_run_uses_generated_turn_and_shared_budget_in_reports(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # This budget regression exercises answer calls, so start with a known product.
    from bot_core.conversations import Channel, Conversation, ConversationStore

    original_create = ConversationStore.create

    def create_product_session(
        store: ConversationStore,
        channel: Channel,
        persona_id: str,
        profile_id: str | None,
        *,
        owner_account_id: str,
        doc_group: str = "simplybot",
    ) -> Conversation:
        conversation = original_create(
            store,
            channel,
            persona_id,
            profile_id,
            owner_account_id=owner_account_id,
            doc_group=doc_group,
        )
        conversation.product_id = "pko_konto_za_zero"
        return conversation

    monkeypatch.setattr(ConversationStore, "create", create_product_session)
    requests: list[dict[str, object]] = []
    caller_turns = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal caller_turns
        body = json.loads(request.content)
        requests.append(body)
        if request.url.path.endswith("/decisions"):
            answer = {"type": "choice", "choice": "fees_question", "confidence": 0.99}
            return httpx.Response(
                200, json={"answers": {"intent": answer}, "usage": {"cost": "0.001"}}
            )
        if "response_format" in body:  # odpowiadający (D-143): JSON w treści, nie tool call
            content = json.dumps({"sentences": ["Nie mam wystarczających danych."], "sources": []})
            return httpx.Response(
                200,
                json={
                    "choices": [{"finish_reason": "stop", "message": {"content": content}}],
                    "usage": {"cost": "0.001"},
                },
            )
        tool = body["tool_choice"]["function"]["name"]
        # Distinguish existing caller schema from classifier without mocking either.
        schema = body["tools"][0]["function"]["parameters"]
        if "say" in schema["properties"]:
            caller_turns += 1
            return response(
                {
                    "say": "Proszę powtórzyć" if caller_turns == 1 else "Dziękuję",
                    "status": "continue" if caller_turns == 1 else "goal_met",
                },
                tool,
            )
        raise AssertionError(f"unexpected tool {tool}")

    budgets: list[object] = []

    def client(key: str, **kwargs: object) -> OpenRouterClient:
        budgets.append(kwargs["budget"])
        return OpenRouterClient(
            key,
            budget=kwargs["budget"],  # type: ignore[arg-type]
            transport=httpx.MockTransport(handler),
        )

    monkeypatch.setenv("OPENROUTER_API_KEY", "synthetic-test-key")
    # Hostile local settings must not attach the simulator to real services/accounts.
    monkeypatch.setenv("BOT_CORE_MOCK_BANK_URL", "http://must-not-call.invalid")
    monkeypatch.setenv("BOT_CORE_ACCOUNTS_DB_PATH", str(tmp_path / "must-not-create.sqlite"))

    def shared_decider(key: str, criteria: dict[str, str], **kwargs: object) -> DecisionsClient:
        budgets.append(kwargs["budget"])
        return DecisionsClient(
            key,
            criteria,
            budget=kwargs["budget"],  # type: ignore[arg-type]
            transport=httpx.MockTransport(handler),
        )

    monkeypatch.setattr(cli, "DecisionsClient", shared_decider)
    monkeypatch.setattr(cli, "OpenRouterClient", client)
    monkeypatch.setattr(cli, "REPORTS", tmp_path)
    code = asyncio.run(cli.main_async(Decimal("0.1"), 3, "llm", "SC-03", False, False))
    report = json.loads((tmp_path / "llm.json").read_text())
    row = report["results"][0]
    assert code == 0
    assert row["outcome"] == "goal_achieved" and row["verified"] is False
    assert row["turns"] == 2
    assert any(t["text"] == "Proszę powtórzyć" for t in row["transcript"])
    # D-110: zapytanie to pytanie klienta, więc „Proszę powtórzyć” nie trafia już w fake
    # wiedzę (wcześniej klasyfikator podstawiał „opłata bankomat”) i druga odpowiedź nie powstaje.
    assert report["spent_usd"] == "0.005"  # 3 classifier + 1 answer + 1 caller
    assert row["cost_usd"] == "0.005"
    assert len(requests) == 5
    assert budgets and all(b is budgets[0] for b in budgets)
    assert "goal_achieved" in (tmp_path / "llm.md").read_text()
    assert not (tmp_path / "must-not-create.sqlite").exists()


@pytest.mark.parametrize("args,env", [(["--llm"], "0"), ([], "1")])
def test_paid_mode_requires_key(
    monkeypatch: pytest.MonkeyPatch,
    args: list[str],
    env: str,
) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setenv("EVAL_SIMULATOR_LLM", env)
    monkeypatch.setattr(sys, "argv", ["eval_simulator", *args])
    assert cli.main() == 2


def test_explicit_stub_overrides_environment_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EVAL_SIMULATOR_LLM", "1")
    monkeypatch.setattr(sys, "argv", ["eval_simulator", "--stub", "--scenario", "SC-03"])
    assert cli.main() == 0


@pytest.mark.parametrize("scenario_id", [f"SC-0{n}" for n in range(1, 7)])
def test_real_caller_accepts_all_scenarios(scenario_id: str) -> None:
    from eval_simulator.caller import LLMCaller, Move
    from eval_simulator.scenarios import load_scenario

    caller = LLMCaller(
        OpenRouterClient(
            "synthetic",
            transport=httpx.MockTransport(
                lambda r: response(
                    {"say": "Proszę powtórzyć", "status": "continue"},
                    "classify_intents",
                )
            ),
        )
    )
    assert caller.next_utterance(load_scenario(scenario_id), []) == Move(
        "Proszę powtórzyć",
        "continue",
    )


def test_generated_secret_is_redacted_before_next_turn_and_report(tmp_path: Path) -> None:
    from bot_core.classifier import Classification
    from bot_core.config import Settings
    from bot_core.main import create_app
    from eval_simulator.caller import LLMCaller
    from eval_simulator.runner import report_json, report_markdown, run_scenario
    from eval_simulator.scenarios import load_scenario

    received: list[str] = []

    class Classifier:
        def classify(self, text: str) -> Classification:
            received.append(text)
            return Classification("fees_question", "knowledge", search_query="opłata bankomat")

    moves_data: list[dict[str, object]] = [
        {"say": "Kontakt synthetic@example.test", "status": "continue"},
        {"say": "PIN to 1234", "status": "goal_met"},
    ]
    moves = iter(moves_data)
    caller = LLMCaller(
        OpenRouterClient(
            "synthetic",
            transport=httpx.MockTransport(lambda r: response(next(moves), "classify_intents")),
        )
    )
    app = create_app(
        Settings(
            _env_file=None,
            environment="test",
            knowledge_client="fake",
            classifier_backend="stub",
            accounts_db_path=str(tmp_path / "privacy.sqlite"),
        ),
        classifier=Classifier(),
    )
    budget = CostBudget(Decimal("0.1"))
    result = asyncio.run(run_scenario(app, load_scenario("SC-03"), caller, budget))
    assert result.outcome == "goal_achieved"
    # D-112: jedna klasyfikacja na wypowiedź, z redakcją kolejnej tury.
    assert len(received) == 2 and "[EMAIL]" in received[1]
    assert all("synthetic@example.test" not in text for text in received)
    text = json.dumps(report_json([result], budget, "test")) + report_markdown(
        [result], budget, "test"
    )
    assert "synthetic@example.test" not in text
    assert "1234" not in text
    assert "[SEKRET]" in text


def test_valid_escalation_at_exact_budget_limit_is_pass(tmp_path: Path) -> None:
    from bot_core.classifier import Classification
    from bot_core.config import Settings
    from bot_core.main import create_app
    from eval_simulator.runner import run_scenario
    from eval_simulator.scenarios import load_scenario

    budget = CostBudget(Decimal("0.01"))

    class Classifier:
        def classify(self, text: str) -> Classification:
            budget.reserve(Decimal("0.01"))
            budget.settle(Decimal("0.01"))
            return Classification("human_agent", "escalation")

    app = create_app(
        Settings(
            _env_file=None,
            environment="test",
            knowledge_client="fake",
            classifier_backend="stub",
            accounts_db_path=str(tmp_path / "boundary.sqlite"),
        ),
        classifier=Classifier(),
    )
    result = asyncio.run(run_scenario(app, load_scenario("SC-04"), cli.ThinStubCaller(), budget))
    assert result.outcome == "escalated" and result.as_expected
    assert result.cost_usd == "0.01"


def test_refused_reservation_stops_run_even_if_smaller_request_would_fit() -> None:
    budget = CostBudget(Decimal("0.01"))
    with pytest.raises(BudgetExceeded):
        budget.reserve(Decimal("0.02"))
    assert budget.exhausted
    with pytest.raises(BudgetExceeded):
        budget.reserve(Decimal("0.001"))
