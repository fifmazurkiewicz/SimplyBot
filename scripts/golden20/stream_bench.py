"""D-143: pomiar czasu do pierwszego zdania, czasu całkowitego i tokenów (czat i głos).

Użycie (klucze z własnego środowiska; PYTHONPATH wskazuje wersję bot-core do pomiaru):
  OPENROUTER_API_KEY=... RAGGER_API_KEY=... RAGGER_BASE_URL=http://localhost:8000 \
  PYTHONPATH=services/bot-core/src python scripts/golden20/stream_bench.py --out wynik.json
Porównanie main vs gałąź: ten sam skrypt z PYTHONPATH main i gałęzi (osobne przebiegi).
Wspólny Ragger tylko do odczytu; twardy limit kosztu przez --limit-usd.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import tempfile
import time
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any

import run as golden  # scripts/golden20/run.py


async def one(case: dict[str, Any], channel: str, app: Any, store: Any) -> dict[str, Any]:
    from bot_core.turns import run_turn

    conv = store.create(channel, "default", None, owner_account_id="eval")
    conv.doc_group = "pko"
    deps = replace(app.state.turn_deps, group_access=None)
    t0 = time.perf_counter()
    first: int | None = None
    parts: list[str] = []
    async for ev in run_turn(conv, case["query"], deps):
        if ev.kind == "sentence" and ev.text:
            if first is None:
                first = int((time.perf_counter() - t0) * 1000)
            parts.append(ev.text)
    total = int((time.perf_counter() - t0) * 1000)
    debug = next((t.debug_trace for t in reversed(conv.turns) if t.role == "bot"), None) or {}
    llm = ((debug.get("timing") or {}).get("llm") or {}).get("answer_llm_ms") or {}
    ans = debug.get("answer") or {}
    answer = " ".join(parts)
    return {
        "id": case["id"][:40],
        "channel": channel,
        "must_abstain": case["must_abstain"],
        "outcome": golden._outcome(debug),
        "abstain_reason": ans.get("abstain_reason"),
        "first_sentence_ms": first,
        "total_ms": total,
        "llm_ttft_ms": llm.get("ttft_ms"),
        "llm_first_sentence_ms": llm.get("first_sentence_ms"),
        "llm_total_ms": llm.get("total_ms"),
        "output_tokens": llm.get("output_tokens"),
        "sources": [c.get("title") for c in (ans.get("model") or {}).get("sources", [])],
        "answer": answer,
    }


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit-usd", default="0.15")
    ap.add_argument("--answerable", type=int, default=4)
    ap.add_argument("--abstain", type=int, default=2)
    ap.add_argument(
        "--extra", action="append", default=[], help="dodatkowe pytanie (np. dopytanie)"
    )
    ap.add_argument("--golden", default=golden.DEFAULT_GOLDEN)
    args = ap.parse_args()
    from bot_core import openrouter
    from bot_core.config import Settings
    from bot_core.conversations import ConversationStore
    from bot_core.main import create_app

    budgets: list[Any] = []
    orig = openrouter.ProcessSpendBudget.__init__

    def tracking(self: Any, limit: Decimal) -> None:
        orig(self, limit)
        budgets.append(self)

    openrouter.ProcessSpendBudget.__init__ = tracking  # type: ignore[method-assign]
    tmp = tempfile.mkdtemp(prefix="streambench-")
    app = create_app(
        Settings(
            environment="test",
            accounts_db_path=f"{tmp}/a.sqlite",
            conversations_db_path=f"{tmp}/c.sqlite",
            openrouter_daily_spend_limit_usd=Decimal(args.limit_usd),
        )
    )
    store = ConversationStore(f"{tmp}/s.sqlite")
    cases = golden.pick_cases(args.golden, golden.SEED)
    chosen = [c for c in cases if not c["must_abstain"]][: args.answerable]
    chosen += [c for c in cases if c["must_abstain"]][: args.abstain]
    chosen += [
        {"id": f"extra-{i}", "query": q, "must_abstain": False} for i, q in enumerate(args.extra)
    ]
    results = []
    for case in chosen:
        for channel in ("text", "voice"):
            try:
                results.append(await one(case, channel, app, store))
            except Exception as exc:  # jeden przypadek nie zatrzymuje przebiegu
                results.append({"id": case["id"][:40], "channel": channel, "error": repr(exc)})
            r = results[-1]
            print(
                channel, r.get("first_sentence_ms"), r.get("total_ms"), r.get("outcome"), flush=True
            )
    spent = sum((b._spent for b in budgets), Decimal(0))
    Path(args.out).write_text(
        json.dumps({"cost_usd": str(spent), "results": results}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"cost ${spent}")


if __name__ == "__main__":
    asyncio.run(main())
