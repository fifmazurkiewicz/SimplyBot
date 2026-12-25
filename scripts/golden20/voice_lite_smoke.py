# ruff: noqa: B023  (lambda wywoływana synchronicznie w tej samej iteracji)
"""D-150: krótki płatny smoke głosu na flash-lite — 3 pytania wiedzowe, bez oceny jakości.

Bez Raggera: prawdziwy `KnowledgeAnswerer` (channel=voice) i OpenRouter, zmyślone dokumenty.
Pierwszy błąd dostawcy (np. 402) przerywa pomiar. Limit wydatków `--limit-usd`.
  PYTHONPATH=services/bot-core/src uv run --env-file <.env> \
    python scripts/golden20/voice_lite_smoke.py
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
from bot_core.config import DEFAULT_VOICE_ANSWER_MODEL
from bot_core.knowledge import Hit, SearchResult
from bot_core.spans import llm_timings

QUESTIONS = [
    "Ile kosztuje przelew SEPA przez internet?",
    "A ile ten sam przelew w oddziale?",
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
    ap.add_argument("--limit-usd", default="0.08")
    args = ap.parse_args()
    budget = openrouter.ProcessSpendBudget(Decimal(args.limit_usd))
    client = openrouter.OpenRouterClient(
        os.environ["OPENROUTER_API_KEY"], timeout=30.0, budget=budget
    )
    answerer = KnowledgeAnswerer(client, voice_model=DEFAULT_VOICE_ANSWER_MODEL)
    calls: list[dict[str, Any]] = []
    cost_of = openrouter.usage_cost

    def usage_cost(data: Any) -> Decimal | None:
        usage = data.get("usage") or {}
        details = usage.get("prompt_tokens_details") or {}
        calls.append({"model": data.get("model"), "cached_tokens": details.get("cached_tokens")})
        return cost_of(data)

    openrouter.usage_cost = usage_cost
    for question in QUESTIONS:
        started = time.perf_counter()
        marks: dict[str, int] = {}
        timings: dict[str, dict[str, int | None]] = {}
        llm_timings.set(timings)
        reply = answerer.answer(
            SearchResult("ok", HITS),
            question,
            channel="voice",
            on_sentence=lambda _s: marks.setdefault(
                "ms", int((time.perf_counter() - started) * 1000)
            ),
        )
        trace = reply.answer_trace or {}
        if trace.get("abstain_reason") in ("provider_error", "timeout"):
            print(f"spent ${budget._spent}")
            raise SystemExit(f"STOP: {trace.get('detail')}")
        llm = timings["answer_llm_ms"]
        print(
            json.dumps(
                {
                    **calls[-1],
                    "ttft_ms": llm["ttft_ms"],
                    "first_sentence_ms": marks.get("ms"),
                    "abstain_reason": trace.get("abstain_reason"),
                    "validated": trace.get("abstain_reason") is None,
                },
                ensure_ascii=False,
            ),
            flush=True,
        )
        time.sleep(4)
    print(f"spent ${budget._spent}")


if __name__ == "__main__":
    main()
