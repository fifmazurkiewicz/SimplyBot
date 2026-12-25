"""D-149: cache promptu systemowego — 4 pytania wiedzowe dwa razy na stałych dokumentach.

Bez Raggera i aplikacji: prawdziwy `KnowledgeAnswerer` i OpenRouter (płatne, `--limit-usd`).
Pierwszy błąd dostawcy (np. 402) przerywa pomiar, bez ponawiania. Dokumenty są zmyślone.
  PYTHONPATH=services/bot-core/src uv run --env-file <.env> python scripts/golden20/prefix_bench.py
`--probe` dodatkowo sprawdza breakpoint na prompcie wydłużonym ponad minimum dostawcy.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from decimal import Decimal
from typing import Any

from bot_core import openrouter
from bot_core.answer import KnowledgeAnswerer
from bot_core.knowledge import Hit, SearchResult
from bot_core.prompts import ANSWER_TEXT, with_answer_rules
from bot_core.spans import llm_timings

QUESTIONS = [
    "Ile kosztuje przelew SEPA przez internet?",
    "A ile ten sam przelew w oddziale?",
    "Jaka jest opłata za przelew natychmiastowy?",
    "Ile kosztuje wypłata z bankomatu innego banku?",
]
ROW = (
    "Usługa {n}: przelew SEPA w serwisie internetowym 5,00 zł, w oddziale 15,00 zł; przelew "
    "natychmiastowy 10,00 zł; wypłata z bankomatu innego banku 7,00 zł. Opłatę pobiera się "
    "w dniu realizacji dyspozycji z rachunku zleceniodawcy.\n"
)
HITS = [
    Hit(f"doc-{d}", f"Taryfa testowa {d}", "".join(ROW.format(n=n) for n in range(4)), "s. 1", 0.9)
    for d in range(3)
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit-usd", default="0.06")
    ap.add_argument("--probe", action="store_true")
    args = ap.parse_args()

    calls: list[dict[str, Any]] = []
    cost_of = openrouter.usage_cost

    def usage_cost(data: Any) -> Decimal | None:
        cost = cost_of(data)
        usage = data.get("usage") or {}
        details = usage.get("prompt_tokens_details") or {}
        calls.append(
            {
                "prompt_tokens": usage.get("prompt_tokens"),
                "cached_tokens": details.get("cached_tokens"),
                "cache_write_tokens": details.get("cache_write_tokens"),
                "cost_usd": str(cost),
            }
        )
        return cost

    openrouter.usage_cost = usage_cost
    budget = openrouter.ProcessSpendBudget(Decimal(args.limit_usd))
    client = openrouter.OpenRouterClient(
        os.environ["OPENROUTER_API_KEY"], timeout=30.0, budget=budget
    )
    answerer = KnowledgeAnswerer(client)

    def ask(label: str, question: str, system_prompt: str | None = None) -> None:
        started = time.perf_counter()
        marks: dict[str, int] = {}
        timings: dict[str, dict[str, int | None]] = {}
        llm_timings.set(timings)
        reply = answerer.answer(
            SearchResult("ok", HITS),
            question,
            system_prompt=system_prompt,
            on_sentence=lambda _s: marks.setdefault(
                "ms", int((time.perf_counter() - started) * 1000)
            ),
        )
        trace = reply.answer_trace or {}
        if trace.get("abstain_reason") in ("provider_error", "timeout"):
            print(f"spent ${budget._spent}")
            raise SystemExit(f"STOP: {trace.get('detail')}")
        llm = timings["answer_llm_ms"]
        row = {
            "run": label,
            **calls[-1],
            "ttft_ms": llm["ttft_ms"],
            "total_ms": llm["total_ms"],
            "first_sentence_ms": marks.get("ms"),
        }
        print(json.dumps(row, ensure_ascii=False), flush=True)
        time.sleep(4)  # cache dostawcy pojawia się z opóźnieniem

    for round_no in (1, 2):
        for question in QUESTIONS:
            ask(f"round{round_no}", question)
    if args.probe:
        # Sama powtarzana treść, tylko żeby przekroczyć minimum — nie trafia do produktu.
        long_prompt = ANSWER_TEXT + "\n" + "Odpowiadaj jasno i rzeczowo po polsku.\n" * 250
        if len(with_answer_rules(long_prompt, "text")) < 16000:
            raise SystemExit("probe prompt too short")
        for question in QUESTIONS[:3]:
            ask("probe-long", question, long_prompt)
    print(f"spent ${budget._spent}")


if __name__ == "__main__":
    main()
