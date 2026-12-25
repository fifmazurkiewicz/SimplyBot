"""D-144: rozmowy wieloturowe — tokeny wejścia/cache, TTFT, czasy, koszt i treść odpowiedzi.

Użycie jak `stream_bench.py` (klucze ze środowiska, PYTHONPATH wskazuje mierzoną wersję
bot-core; main vs gałąź to osobne przebiegi):
  PYTHONPATH=services/bot-core/src python scripts/golden20/cache_bench.py --out wynik.json
Usage czytamy z odpowiedzi dostawcy, więc pomiar działa też na wersji bez liczników w Debug.
`shared_prefix_chars`: wspólny początek zapytania z poprzednią turą tej samej rozmowy.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import tempfile
import time
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any

import run as golden  # scripts/golden20/run.py

SEPA = ["Ile kosztuje przelew SEPA?", "a w oddziale?", "a w aplikacji?"]
CALLS: list[dict[str, Any]] = []  # wywołania LLM bieżącej tury
ANSWER_INPUT: list[str] = []  # zapytanie do modelu odpowiedzi w bieżącej turze


def conversations(golden_path: str) -> list[tuple[str, str, list[str]]]:
    """(nazwa, kanał, pytania). Golden: jeden przypadek z odpowiedzią i jeden z odmową."""
    cases = golden.pick_cases(golden_path, golden.SEED)
    answerable = next(c for c in cases if not c["must_abstain"])["query"]
    abstain = next(c for c in cases if c["must_abstain"])["query"]
    follow = "a możesz to powtórzyć dokładniej, z kwotami?"
    return [
        ("sepa", "text", SEPA),
        ("sepa", "voice", SEPA),
        ("golden", "text", [answerable, follow]),
        ("golden", "voice", [answerable, follow]),
        ("abstain", "text", [abstain, "a w oddziale?"]),
    ]


def instrument() -> None:
    from bot_core import openrouter

    cost_of = openrouter.usage_cost
    complete = openrouter.OpenRouterClient.complete

    def usage_cost(data: Any) -> Decimal | None:
        cost = cost_of(data)
        usage = data.get("usage") or {}
        details = usage.get("prompt_tokens_details") or {}
        CALLS.append(
            {
                "model": data.get("model"),
                "prompt_tokens": usage.get("prompt_tokens"),
                "cached_tokens": details.get("cached_tokens"),
                "cache_write_tokens": details.get("cache_write_tokens"),
                "cost_usd": str(cost),
            }
        )
        return cost

    def wrapped(self: Any, text: str, schema: Any, prompt: str, **kw: Any) -> Any:
        if kw.get("tool_name") == "answer_knowledge":
            ANSWER_INPUT.append(prompt + "\n" + text)
        return complete(self, text, schema, prompt, **kw)

    openrouter.usage_cost = usage_cost
    openrouter.OpenRouterClient.complete = wrapped  # type: ignore[method-assign]


async def turn(conv: Any, query: str, deps: Any) -> dict[str, Any]:
    from bot_core.turns import run_turn

    CALLS.clear()
    ANSWER_INPUT.clear()
    t0 = time.perf_counter()
    first: int | None = None
    parts: list[str] = []
    async for ev in run_turn(conv, query, deps):
        if ev.kind == "sentence" and ev.text:
            if first is None:
                first = int((time.perf_counter() - t0) * 1000)
            parts.append(ev.text)
    total = int((time.perf_counter() - t0) * 1000)
    debug = next((t.debug_trace for t in reversed(conv.turns) if t.role == "bot"), None) or {}
    llm = ((debug.get("timing") or {}).get("llm") or {}).get("answer_llm_ms") or {}
    ans = debug.get("answer") or {}
    return {
        "query": query,
        "outcome": golden._outcome(debug),
        "abstain_reason": ans.get("abstain_reason"),
        "first_sentence_ms": first,
        "turn_ms": total,
        "llm_ttft_ms": llm.get("ttft_ms"),
        "llm_total_ms": llm.get("total_ms"),
        "calls": list(CALLS),
        "sources": [
            f"{s.get('title')} | {s.get('locator')}"
            for s in (ans.get("model") or {}).get("sources", [])
        ],
        "documents": sorted(ans.get("documents") or []),
        "answer": " ".join(parts),
    }


async def fixed_documents(app: Any) -> list[dict[str, Any]]:
    """Te same fragmenty w trzech turach: czy sam układ zapytania daje trafienia w cache."""
    found = await app.state.turn_deps.knowledge.search(
        SEPA[0], groups=["pko"], top_k=10, trace_id="cachebench"
    )
    rows: list[dict[str, Any]] = []
    for channel in ("text", "voice"):
        previous, history = "", ""
        for number, query in enumerate(SEPA, 1):
            CALLS.clear()
            ANSWER_INPUT.clear()
            marks_before = time.perf_counter()
            reply = await asyncio.to_thread(
                app.state.turn_deps.answerer.answer,
                found,
                query,
                channel=channel,
                history=history,
                on_sentence=lambda _s: None,
            )
            current = ANSWER_INPUT[-1] if ANSWER_INPUT else ""
            answer = " ".join(reply.sentences)
            rows.append(
                {
                    "conversation": "fixed-docs",
                    "channel": channel,
                    "turn": number,
                    "query": query,
                    "llm_total_ms": int((time.perf_counter() - marks_before) * 1000),
                    "calls": list(CALLS),
                    "input_chars": len(current),
                    "shared_prefix_chars": (
                        len(os.path.commonprefix([previous, current])) if previous else None
                    ),
                    "sources": [f"{h.title} | {h.locator}" for h in reply.citations],
                    "answer": answer,
                }
            )
            previous = current
            history += f"Klient: {query}\nBot: {answer}\n"
            print("fixed-docs", channel, number, rows[-1]["llm_total_ms"], flush=True)
            await asyncio.sleep(5)  # cache dostawcy pojawia się z opóźnieniem
    return rows


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit-usd", default="0.14")
    ap.add_argument("--golden", default=golden.DEFAULT_GOLDEN)
    ap.add_argument("--fixed-docs", action="store_true", help="tylko pomiar na stałych fragmentach")
    args = ap.parse_args()
    from bot_core import openrouter
    from bot_core.config import Settings
    from bot_core.conversations import ConversationStore
    from bot_core.main import create_app

    instrument()
    budgets: list[Any] = []
    orig = openrouter.ProcessSpendBudget.__init__

    def tracking(self: Any, limit: Decimal) -> None:
        orig(self, limit)
        budgets.append(self)

    openrouter.ProcessSpendBudget.__init__ = tracking  # type: ignore[method-assign]
    tmp = tempfile.mkdtemp(prefix="cachebench-")
    app = create_app(
        Settings(
            environment="test",
            accounts_db_path=f"{tmp}/a.sqlite",
            conversations_db_path=f"{tmp}/c.sqlite",
            openrouter_daily_spend_limit_usd=Decimal(args.limit_usd),
        )
    )
    store = ConversationStore(f"{tmp}/s.sqlite")
    deps = replace(app.state.turn_deps, group_access=None)
    results = []
    if args.fixed_docs:
        results = await fixed_documents(app)
    for name, channel, queries in [] if args.fixed_docs else conversations(args.golden):
        conv = store.create(channel, "default", None, owner_account_id="eval")
        conv.doc_group = "pko"
        previous = ""
        for number, query in enumerate(queries, 1):
            try:
                row = await turn(conv, query, deps)
                current = ANSWER_INPUT[-1] if ANSWER_INPUT else ""
                row["input_chars"] = len(current)
                row["shared_prefix_chars"] = (
                    len(os.path.commonprefix([previous, current])) if previous else None
                )
                previous = current
            except Exception as exc:  # jedna tura nie zatrzymuje przebiegu
                row = {"query": query, "error": repr(exc)}
            results.append({"conversation": name, "channel": channel, "turn": number, **row})
            print(name, channel, number, row.get("outcome"), row.get("turn_ms"), flush=True)
    spent = sum((b._spent for b in budgets), Decimal(0))
    Path(args.out).write_text(
        json.dumps({"cost_usd": str(spent), "results": results}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"cost ${spent}")


if __name__ == "__main__":
    asyncio.run(main())
