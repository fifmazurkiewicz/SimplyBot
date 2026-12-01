"""Prowadzi rozmowę rozmówcy z bot-core przez POST /v1/conversations/{id}/turns (ASGI)."""

import asyncio
import json
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from typing import Any

import httpx
from bot_core.accounts.deps import CSRF_HEADER
from bot_core.openrouter import OpenRouterError
from bot_core.redaction import redact
from bot_core.tracing import LangfuseTracer, Tracer
from fastapi import FastAPI

from eval_simulator.budget import CostBudget
from eval_simulator.caller import Caller
from eval_simulator.scenarios import Outcome, Scenario

MAX_TURNS = 8
BASE = "http://bot-core.test"
# Lokalne konto ASGI (nie produkcja): CORE-14 wymaga sesji + CSRF na /v1/conversations.
EVAL_LOGIN = "eval-simulator"
EVAL_PASSWORD = "eval-sim-local-only-1"  # noqa: S105 — lokalne ASGI, nie sekret produkcyjny


@dataclass
class Result:
    scenario_id: str
    title: str
    expected: Outcome
    outcome: Outcome = "failed"
    reason: str = ""
    # Bez stanu mock-banku (poza zakresem: flowy action to CORE-05/06) cel to deklaracja rozmówcy.
    verified: bool = False
    turns: int = 0
    cost_usd: str = "0"
    transcript: list[dict[str, str]] = field(default_factory=list)

    @property
    def as_expected(self) -> bool:
        return self.outcome == self.expected


def parse_sse(body: str) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    for block in body.replace("\r\n", "\n").split("\n\n"):
        name, data = "message", []
        for line in block.split("\n"):
            if line.startswith("event:"):
                name = line[6:].strip()
            elif line.startswith("data:"):
                data.append(line[5:].lstrip())
        if data:
            payload = json.loads("\n".join(data))
            events.append((name, payload if isinstance(payload, dict) else {}))
    return events


async def _login(http: httpx.AsyncClient, app: FastAPI) -> None:
    store = app.state.accounts
    if store.get_by_login(EVAL_LOGIN) is None:
        store.create_account(EVAL_LOGIN, EVAL_PASSWORD, "user")
    response = await http.post(
        "/v1/auth/login", json={"login": EVAL_LOGIN, "password": EVAL_PASSWORD}
    )
    response.raise_for_status()
    csrf = http.cookies.get("sb_csrf") or response.cookies.get("sb_csrf")
    if not csrf:
        raise httpx.RequestError("missing sb_csrf after login")
    http.headers[CSRF_HEADER] = csrf


async def run_scenario(
    app: FastAPI,
    scenario: Scenario,
    caller: Caller,
    budget: CostBudget,
    *,
    max_turns: int = MAX_TURNS,
) -> Result:
    result = Result(scenario.scenario_id, scenario.title, scenario.expected)
    start = budget.spent
    transcript: list[tuple[str, str]] = []
    conversation_id: str | None = None
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE) as http:
            await _login(http, app)
            created = await http.post("/v1/conversations", json={"channel": "text"})
            created.raise_for_status()
            conversation_id = created.json()["conversation_id"]
            transcript.append(("bot", created.json()["greeting"]))
            say = redact(scenario.opening)
            for turn in range(1, max_turns + 1):
                if budget.exhausted:
                    result.reason = "budget exhausted"
                    break
                transcript.append(("caller", say))
                response = await http.post(
                    f"/v1/conversations/{conversation_id}/turns", json={"text": say}
                )
                response.raise_for_status()
                events = parse_sse(response.text)
                final = next((p for n, p in events if n == "final"), {})
                reply = " ".join(p.get("text") or "" for n, p in events if n == "sentence")
                transcript.append(("bot", redact(reply)))
                result.turns = turn
                if not final:
                    result.reason = "bot-core response missing final event"
                    break
                if budget.unsettled:
                    result.reason = "request cost unknown; evaluation stopped"
                    break
                if final.get("intent") == "unclassified" and final.get("confidence") == 0:
                    result.reason = "bot-core provider failure"
                    break
                if final.get("route") == "escalation":
                    result.outcome, result.reason = "escalated", "bot routed to escalation"
                    break
                if final.get("end_conversation"):
                    result.reason = "bot ended conversation without escalation"
                    break
                if budget.exhausted:
                    result.reason = "budget exhausted"
                    break
                move = caller.next_utterance(scenario, transcript)
                if move.status == "goal_met":
                    transcript.append(("caller", redact(move.say)))
                    result.outcome = "goal_achieved"
                    result.reason = "caller reported goal met (mock-bank state not verified)"
                    break
                if move.status == "give_up":
                    transcript.append(("caller", redact(move.say)))
                    result.reason = "caller gave up"
                    break
                say = redact(move.say)
            else:
                result.reason = f"turn limit {max_turns} reached"
    except OpenRouterError as error:
        result.reason = f"simulator provider error: {error}"[:200]
    except httpx.HTTPError as error:
        result.reason = f"bot-core transport error: {type(error).__name__}"
    result.transcript = [{"role": r, "text": t} for r, t in transcript]
    result.cost_usd = str(budget.spent - start)
    if conversation_id is not None:
        tracer: Tracer = app.state.turn_deps.tracer
        tracer.score(conversation_id, "simulation_pass", float(result.as_expected))
        if isinstance(tracer, LangfuseTracer):
            # The CLI is short-lived: drain the existing best-effort sender before exit.
            await asyncio.to_thread(tracer.flush)
    return result


def report_json(results: list[Result], budget: CostBudget, model: str) -> dict[str, Any]:
    return {
        "task": "EVAL-02",
        "model": model,
        "budget_limit_usd": str(budget.limit),
        "spent_usd": str(budget.spent),
        "results": [
            asdict(r)
            | {
                "as_expected": r.as_expected,
                # Local report score (1.0/0.0); Langfuse simulation_pass stays comment-free.
                "score": float(r.as_expected),
            }
            for r in results
        ],
    }


def report_markdown(results: list[Result], budget: CostBudget, model: str) -> str:
    lines = [
        "# EVAL-02 — przebieg symulowanego rozmówcy",
        "",
        f"Model (bot i rozmówca): `{model}`. Koszt z `usage.cost`: "
        f"**{budget.spent} USD** z limitu {budget.limit} USD.",
        "Cel „osiągnięty” to deklaracja rozmówcy; stan mock-banku nie jest sprawdzany "
        "(flowy akcji to CORE-05/06).",
        "",
        "| Scenariusz | Oczekiwany | Wynik | Zgodny | Score | Tury | Koszt USD | Powód |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        lines.append(
            f"| {r.scenario_id} {r.title} | {r.expected} | {r.outcome} | "
            f"{'tak' if r.as_expected else 'nie'} | {float(r.as_expected):.1f} | "
            f"{r.turns} | {Decimal(r.cost_usd):.6f} | {r.reason} |"
        )
    for r in results:
        lines += ["", f"## {r.scenario_id} — transkrypt", ""]
        lines += [f"- **{t['role']}:** {t['text']}" for t in r.transcript]
    return "\n".join(lines) + "\n"
