"""D-154: płatny smoke czatu — pytanie o wypłatę z bankomatu + „pokaż tabelkę”, limit wydatków.

Bez Raggera: prawdziwy `KnowledgeAnswerer` (czat) i OpenRouter, zmyślone dokumenty. Pierwszy błąd
dostawcy przerywa pomiar. Wypisuje odpowiedzi i koszt (bez kluczy).
  PYTHONPATH=services/bot-core/src uv run --env-file <.env> \
    python scripts/golden20/chat_markdown_smoke.py [--limit-usd 0.05]
"""

from __future__ import annotations

import argparse
import os
from decimal import Decimal

from bot_core import openrouter
from bot_core.answer import KnowledgeAnswerer
from bot_core.knowledge import Hit, SearchResult

DOCS = [
    Hit(
        "doc-a",
        "Taryfa opłat — Konto Proste (fikcyjna)",
        "Wypłata z bankomatów banku: 0 zł. Wypłata z innych bankomatów w kraju: 5 zł. "
        "Wypłata z bankomatu za granicą: 3% kwoty, min. 10 zł.",
        "s. 1",
        0.9,
        url="https://bank.example/proste.pdf",
    ),
    Hit(
        "doc-b",
        "Taryfa opłat — Konto Plus (fikcyjna)",
        "Wypłata z bankomatów banku: 0 zł. Wypłata z innych bankomatów w kraju: 2 zł. "
        "Wypłata z bankomatu za granicą: 2% kwoty, min. 8 zł.",
        "s. 1",
        0.9,
        url="https://bank.example/plus.pdf",
    ),
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit-usd", default="0.05")
    args = ap.parse_args()
    budget = openrouter.ProcessSpendBudget(Decimal(args.limit_usd))
    client = openrouter.OpenRouterClient(
        os.environ["OPENROUTER_API_KEY"], timeout=60.0, budget=budget
    )
    answerer = KnowledgeAnswerer(client)
    first = answerer.answer(
        SearchResult("ok", DOCS), "Ile kosztuje wypłata z bankomatu?", channel="text"
    )
    print("--- odpowiedź ---", *first.sentences, sep="\n")
    print("abstain:", (first.answer_trace or {}).get("abstain_reason"))
    again = answerer.reformat("\n\n".join(first.sentences), "a pokaż tabelkę")
    print("--- tabelka ---", *again.sentences, sep="\n")
    print("abstain:", (again.answer_trace or {}).get("abstain_reason"))
    print("spent_usd:", budget._spent)  # noqa: SLF001 - skrypt pomiarowy


if __name__ == "__main__":
    main()
