"""Golden-20: 20 przypadków z golden setu Raggera przez pełną turę bot-core (w procesie).

Użycie (klucze z własnego środowiska, nie z pliku w repo):
  OPENROUTER_API_KEY=... RAGGER_API_KEY=... RAGGER_BASE_URL=http://localhost:8000 \
  PYTHONPATH=services/bot-core/src python scripts/golden20/run.py \
    --out scripts/golden20/results/before.json

Przeliczenie zapisanych wyników nową regułą (bez kosztu):
  python scripts/golden20/run.py --rescore scripts/golden20/results/*.json

Golden set jest tylko do odczytu. Koszt: twardy limit przez openrouter_daily_spend_limit_usd.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import re
import tempfile
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml

DEFAULT_GOLDEN = "/Users/Filip/dev/Ragger/bench/golden/golden-v1.yaml"
SEED = 20260223
STORE: Any = None


def pick_cases(path: str, seed: int) -> list[dict[str, Any]]:
    cases = yaml.safe_load(Path(path).read_text(encoding="utf-8"))["cases"]
    rng = random.Random(seed)  # noqa: S311 (losowanie próby, nie kryptografia)
    answerable = [c for c in cases if "-pko-" in c["id"] and not c["must_abstain"]]
    abstain = [c for c in cases if c["must_abstain"]]
    return rng.sample(answerable, 16) + rng.sample(abstain, 4)


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().replace(",", ".").replace("\u00a0", " "))


def facts_found(answer: str, facts: list[str]) -> list[bool]:
    """Liczby z faktu muszą wystąpić w odpowiedzi; fakt bez liczb: >=60% rdzeni słów (5 znaków)."""
    a = _norm(answer)
    out = []
    for fact in facts:
        f = _norm(fact)
        nums = re.findall(r"\d+(?:\.\d+)?", f)
        if nums:
            out.append(all(re.search(rf"(?<![\d.]){re.escape(n)}(?![\d])", a) for n in nums))
            continue
        stems = {w[:5] for w in re.findall(r"\w{4,}", f)}
        out.append(bool(stems) and sum(s in a for s in stems) / len(stems) >= 0.6)
    return out


def _slug(text: str) -> str:
    import unicodedata

    t = unicodedata.normalize("NFKD", text.lower().replace("ł", "l"))
    return re.sub(r"[^a-z0-9]+", "-", "".join(c for c in t if not unicodedata.combining(c))).strip(
        "-"
    )


def good_doc_in_hits(hits: list[dict[str, Any]], docs: list[str]) -> bool:
    """Slug dokumentu z golden setu zawiera slug tytułu trafienia (>=2 słowa tytułu)."""
    for hit in hits:
        title = _slug(str(hit.get("title", "")))
        if len(title.split("-")) >= 2 and any(title in d for d in docs):
            return True
    return False


# Nazwany brak informacji w dokumentach (D-137). Metoda regułowa, bez LLM: odpowiedź po
# normalizacji (małe litery) musi zawierać frazę, w której brak dotyczy informacji/danych/
# dokumentów. Fraza o treści merytorycznej („ubezpieczyciel nie pokrywa") się nie liczy.
_GAP_PATTERNS = [
    r"\bnie mam (tej |takiej )?(informacji|danych)",
    r"\bnie ma (tam |w nich |w dokumentach )?(informacji|danych|szczegółów)",
    r"\bbrak(uje)? (w (udostępnionych |dostępnych |tych )?dokumentach"
    r"|(szczegółowych? )?(informacji|danych|katalogu|wykazu|listy))",
    r"\bw (udostępnionych |dostępnych |tych )?dokumentach brak",
    r"\bbrakuje (natomiast |jednak )?(w (udostępnionych |dostępnych |tych )?dokumentach )?"
    r"(szczegółow|konkretn|pełn|zamkni|informacji|danych)",
    r"\bdokumenty (te )?nie (zawierają|podają|precyzują|określają|wskazują|wymieniają)",
    r"\bnie (zawierają|podają|precyzują|określają|wymieniają) (one )?"
    r"(informacji|szczegółów|konkretnych|pełnej|listy|katalogu)",
    r"\bnie (znalazłem|znaleziono) (tej |takiej )?(informacji|danych)",
]


def names_missing_info(answer: str) -> bool:
    """Czy odpowiedź wprost nazywa brak informacji w dokumentach (D-137)."""
    a = _norm(answer)
    return any(re.search(p, a) for p in _GAP_PATTERNS)


def score_case(
    must_abstain: bool, outcome: str, answer: str, found: list[bool]
) -> tuple[bool, bool]:
    """(zaliczone wg reguły D-137, zaliczone wg reguły ścisłej sprzed D-137).

    must_abstain: odmowa albo odpowiedź częściowa z nazwanym brakiem; dopytanie nie.
    """
    if must_abstain:
        strict = outcome == "abstained"
        return strict or (outcome == "answered" and names_missing_info(answer)), strict
    ok = outcome == "answered" and bool(found) and all(found)
    return ok, ok


def rescore_file(path: str) -> tuple[int, int, int]:
    """Przelicza zapisany wynik bez wywołań płatnych; zwraca (zaliczone, ścisłe, razem)."""
    p = Path(path)
    data = json.loads(p.read_text(encoding="utf-8"))
    for r in data["results"]:
        if "error" in r:
            r["pass"] = r["pass_strict"] = False
            continue
        r["pass"], r["pass_strict"] = score_case(
            r["must_abstain"], r["outcome"], r["answer"], r["facts_found"]
        )
        r["named_gap"] = names_missing_info(r["answer"])
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    res = data["results"]
    return sum(r["pass"] for r in res), sum(r["pass_strict"] for r in res), len(res)


def _outcome(debug: dict[str, Any]) -> str:
    reason = (debug.get("outcome") or {}).get("reason", "")
    if reason == "clarify":
        return "clarify"
    if reason == "answer_with_citation" and not (debug.get("answer") or {}).get("abstain_reason"):
        return "answered"
    return "abstained"


async def run_one(case: dict[str, Any], app: Any, group: str) -> dict[str, Any]:
    from bot_core.turns import run_turn

    conv = STORE.create("text", "default", None, owner_account_id="eval")
    conv.doc_group = group
    deps = replace(app.state.turn_deps, group_access=None)
    parts: list[str] = []
    async for ev in run_turn(conv, case["query"], deps):
        if ev.kind == "sentence" and ev.text:
            parts.append(ev.text)
    debug = next((t.debug_trace for t in reversed(conv.turns) if t.role == "bot"), None) or {}
    answer = " ".join(parts)
    hits = ((debug.get("ragger") or {}).get("response") or {}).get("hits") or []
    docs = [c["doc"] for c in case["expected_evidence"]]
    outcome = _outcome(debug)
    found = facts_found(answer, case["expected_facts"]) if case["expected_facts"] else []
    ans = debug.get("answer") or {}
    ok, strict = score_case(case["must_abstain"], outcome, answer, found)
    return {
        "id": case["id"],
        "query": case["query"],
        "must_abstain": case["must_abstain"],
        "outcome": outcome,
        "abstain_reason": ans.get("abstain_reason"),
        "model_reason": (ans.get("model") or {}).get("reason"),
        "intent": ((debug.get("classifier") or {}).get("output") or {}),
        "rewrite": debug.get("query_rewrite"),
        "ragger_query": ((debug.get("ragger") or {}).get("request") or {}).get("query"),
        "hit_docs": hits,
        "good_doc_in_hits": good_doc_in_hits(hits, docs) if docs else None,
        "answer": answer,
        "expected_facts": case["expected_facts"],
        "expected_evidence": case["expected_evidence"],
        "facts_found": found,
        "named_gap": names_missing_info(answer),
        "pass": ok,
        "pass_strict": strict,
    }


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    ap.add_argument("--rescore", nargs="+", help="przelicz zapisane wyniki (bez wywołań płatnych)")
    ap.add_argument("--golden", default=DEFAULT_GOLDEN)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--group", default="pko")
    ap.add_argument("--limit-usd", default="0.30")
    ap.add_argument("--only", help="id zawiera (debug)")
    args = ap.parse_args()
    if args.rescore:
        for f in args.rescore:
            ok, strict, n = rescore_file(f)
            print(f"{f}: {ok}/{n} (reguła ścisła: {strict}/{n})")
        return
    if not args.out:
        ap.error("--out jest wymagane bez --rescore")

    from bot_core import openrouter
    from bot_core.config import Settings
    from bot_core.main import create_app

    budgets: list[Any] = []
    orig_init = openrouter.ProcessSpendBudget.__init__

    def tracking_init(self: Any, limit: Decimal) -> None:
        orig_init(self, limit)
        budgets.append(self)

    openrouter.ProcessSpendBudget.__init__ = tracking_init  # type: ignore[method-assign]
    tmp = tempfile.mkdtemp(prefix="golden20-")
    settings = Settings(
        environment="test",
        accounts_db_path=f"{tmp}/accounts.sqlite",
        conversations_db_path=f"{tmp}/conv.sqlite",
        openrouter_daily_spend_limit_usd=Decimal(args.limit_usd),
    )
    app = create_app(settings)
    cases = pick_cases(args.golden, args.seed)
    if args.only:
        cases = [c for c in cases if args.only in c["id"]]
    global STORE
    from bot_core.conversations import ConversationStore

    STORE = ConversationStore(f"{tmp}/store.sqlite")
    results = []
    for case in cases:
        try:
            results.append(await run_one(case, app, args.group))
        except Exception as exc:  # jeden przypadek nie zatrzymuje przebiegu
            results.append(
                {"id": case["id"], "query": case["query"], "error": repr(exc), "pass": False}
            )
        print(("PASS " if results[-1]["pass"] else "FAIL ") + case["id"][:70], flush=True)
    spent = sum((b._spent for b in budgets), Decimal(0))
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(
        json.dumps(
            {"seed": args.seed, "group": args.group, "cost_usd": str(spent), "results": results},
            ensure_ascii=False,
            indent=2,
            default=str,
        ),
        encoding="utf-8",
    )
    print(f"pass {sum(r['pass'] for r in results)}/{len(results)}  cost ${spent}")


if __name__ == "__main__":
    asyncio.run(main())
