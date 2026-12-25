# ruff: noqa: B023  (lambda wywoływana synchronicznie w tej samej iteracji)
"""D-150: porównanie modeli odpowiedzi w głosie na 20 przypadkach golden20 (płatne).

Dokumenty z Raggera pobierane raz na pytanie (surowe pytanie, bez rewrite) i używane dla obu
modeli. Kanał voice, prawdziwy `KnowledgeAnswerer`. 402/błąd dostawcy przerywa przebieg.
  PYTHONPATH=services/bot-core/src uv run --env-file <.env> python \
    scripts/golden20/voice_compare.py --out <wynik.json>
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import time
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
from bot_core import openrouter
from bot_core.answer import KnowledgeAnswerer
from bot_core.knowledge import SearchResult
from bot_core.ragger_client import HttpRaggerClient
from bot_core.spans import llm_timings
from run import DEFAULT_GOLDEN, SEED, facts_found, names_missing_info, pick_cases

MODELS = ["google/gemini-3.8-flash", "google/gemini-3.5-flash-lite"]


async def fetch_hits(cases: list[dict[str, Any]], group: str) -> dict[str, SearchResult]:
    key = os.environ["RAGGER_API_KEY"]
    async with httpx.AsyncClient(
        base_url=os.environ["RAGGER_BASE_URL"].strip(),
        headers={"Authorization": f"Bearer {key}", "X-API-Key": key},
    ) as http:
        ragger = HttpRaggerClient(http, search_timeout_s=30.0)
        return {
            c["id"]: await ragger.search(c["query"], groups=[group], top_k=10, trace_id=c["id"])
            for c in cases
        }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--group", default="pko")
    ap.add_argument("--limit-usd", default="0.30")
    args = ap.parse_args()
    cases = pick_cases(DEFAULT_GOLDEN, SEED)
    searched = asyncio.run(fetch_hits(cases, args.group))

    budget = openrouter.ProcessSpendBudget(Decimal(args.limit_usd))
    client = openrouter.OpenRouterClient(
        os.environ["OPENROUTER_API_KEY"], timeout=45.0, budget=budget
    )
    calls: list[dict[str, Any]] = []
    cost_of = openrouter.usage_cost

    def usage_cost(data: Any) -> Decimal | None:
        cost = cost_of(data)
        usage = data.get("usage") or {}
        details = usage.get("prompt_tokens_details") or {}
        calls.append(
            {
                "model_served": data.get("model"),
                "output_tokens": usage.get("completion_tokens"),
                "prompt_tokens": usage.get("prompt_tokens"),
                "cached_tokens": details.get("cached_tokens"),
                "cost_usd": str(cost),
            }
        )
        return cost

    openrouter.usage_cost = usage_cost
    rows: list[dict[str, Any]] = []
    for case in cases:
        result = searched[case["id"]]
        for model in MODELS:
            answerer = KnowledgeAnswerer(client, voice_model=model)
            before = len(calls)
            started = time.perf_counter()
            marks: dict[str, int] = {}
            timings: dict[str, dict[str, int | None]] = {}
            llm_timings.set(timings)
            reply = answerer.answer(
                result,
                case["query"],
                channel="voice",
                on_sentence=lambda _s: marks.setdefault(
                    "ms", int((time.perf_counter() - started) * 1000)
                ),
            )
            trace = reply.answer_trace or {}
            reason = trace.get("abstain_reason")
            if reason in ("provider_error", "timeout"):
                Path(args.out).write_text(json.dumps(rows, ensure_ascii=False, indent=1))
                print(f"spent ${budget._spent}")
                raise SystemExit(f"STOP {case['id']} {model}: {trace.get('detail')}")
            llm = timings.get("answer_llm_ms") or {}
            answer = " ".join(reply.sentences)
            row = {
                "id": case["id"],
                "query": case["query"],
                "must_abstain": case["must_abstain"],
                "model": model,
                "hits": len(result.hits),
                "hit_titles": [h.title for h in result.hits[:10]],
                "ttft_ms": llm.get("ttft_ms"),
                "first_sentence_ms": marks.get("ms"),
                "total_ms": llm.get("total_ms"),
                **(calls[before] if len(calls) > before else {}),
                "validated": reason is None,
                "abstain_reason": reason,
                "detail": trace.get("detail"),
                "answer": answer,
                "facts_found": facts_found(answer, case["expected_facts"])
                if case["expected_facts"]
                else [],
                "named_gap": names_missing_info(answer),
            }
            rows.append(row)
            print(model, case["id"][:50], reason, row["ttft_ms"], row.get("cost_usd"), flush=True)
    Path(args.out).write_text(json.dumps(rows, ensure_ascii=False, indent=1))
    print(f"spent ${budget._spent}")


if __name__ == "__main__":
    main()
