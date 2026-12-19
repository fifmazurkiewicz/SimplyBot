"""Testy czystej logiki harnessu H4/EVAL-03 (bez sieci)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_SPEC = importlib.util.spec_from_file_location(
    "toipa_eval_harness", ROOT / "scripts" / "toipa_eval_harness.py"
)
assert _SPEC and _SPEC.loader
h = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(h)


def final(**kw: object) -> dict[str, object]:
    return {"intent": "fees_question", "route": "knowledge", "citations": [], **kw}


def test_d106_matrix_expectations_ids_2_3_7_are_clarify_without_ragger() -> None:
    sc = {s["id"]: s["turns"][0] for s in h.load_scenarios()}
    for i in ("2", "3", "7"):
        assert sc[i]["direction"] == "clarify"
        assert sc[i]["ragger"] == "none"
    assert sc["5"]["direction"] == "answer"  # D-114: cała bankowa grupa wiedzy
    assert len(h.load_scenarios()) == 16


def test_clarify_without_debug_is_inferred_from_final() -> None:
    obs = h.observe(final(clarification_needed=True), None)
    assert obs["direction"] == "clarify"
    assert h.judge({"direction": "clarify", "ragger": "none"}, obs) == []


def test_guessed_answer_and_unneeded_ragger_are_reported() -> None:
    dbg = {"outcome": {"reason": "answer_with_citation"}, "ragger": {"response": {}}}
    obs = h.observe(final(citations=[{}]), dbg)
    fails = h.judge({"direction": "clarify", "ragger": "none"}, obs)
    assert len(fails) == 2
    assert "ragger: zbędne wywołanie" in fails


def test_missing_ragger_and_wrong_product_fail() -> None:
    obs = h.observe(final(product_id=None), {"outcome": {"reason": "abstain"}})
    fails = h.judge({"ragger": "call", "product": "konto_aurum"}, obs)
    assert "ragger: brakujące wywołanie" in fails
    assert any(f.startswith("product") for f in fails)


def test_percentile_and_aggregate() -> None:
    assert h.percentile([1, 2, 3, 4], 50) == 2
    assert h.percentile([], 95) is None
    good = h.observe(final(clarification_needed=True, latency_ms={"turn_total_ms": 100}), None)
    exp = {"direction": "clarify", "intents": ["fees_question"]}
    turn = {"expect": exp, "obs": good, "wall_ms": 120, "fails": h.judge(exp, good)}
    bad = dict(turn, fails=["direction: x"])
    runs = [[{"id": "1", "name": "a", "turns": [turn]}], [{"id": "1", "name": "a", "turns": [bad]}]]
    m = h.aggregate(runs, 0.0004, 0.0012)
    assert m["task_success"] == 0.5 and m["intent_accuracy"] == 1.0
    assert m["latency_turn_ms"]["p95"] == 100.0
    assert "| 50% |" in h.render_md({"label": "x", "when": "t", "note": ""}, m)
