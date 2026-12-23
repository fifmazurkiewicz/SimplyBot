"""Ocena golden-20 (D-137): must_abstain zaliczone przy odmowie albo nazwanym braku."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

_RUN = Path(__file__).resolve().parents[3] / "scripts" / "golden20" / "run.py"
_spec = importlib.util.spec_from_file_location("golden20_run", _RUN)
run = importlib.util.module_from_spec(_spec)  # type: ignore[arg-type]
_spec.loader.exec_module(run)  # type: ignore[union-attr]

GAP = (
    "Przedsięwzięcie obejmuje docieplenie. "
    "W udostępnionych dokumentach brakuje natomiast zamkniętego katalogu materiałów."
)


def test_refusal_passes_must_abstain() -> None:
    assert run.score_case(True, "abstained", "Nie mam tej informacji w dokumentach banku.", []) == (
        True,
        True,
    )


def test_partial_answer_with_named_gap_passes_but_not_strictly() -> None:
    assert run.score_case(True, "answered", GAP, []) == (True, False)


def test_partial_answer_without_named_gap_fails() -> None:
    answer = "Ubezpieczyciel w ogóle nie pokrywa kosztów ustanowienia obrońcy."
    assert run.score_case(True, "answered", answer, []) == (False, False)


def test_clarify_fails_even_if_text_mentions_gap() -> None:
    assert run.score_case(True, "clarify", GAP, []) == (False, False)


@pytest.mark.parametrize(
    "text",
    [
        "W dokumentach brak informacji o limicie.",
        "Dokumenty nie zawierają tej kwoty.".replace("tej kwoty", "informacji o kwocie"),
        "Nie ma informacji o takim limicie.",
    ],
)
def test_gap_phrases_detected(text: str) -> None:
    assert run.names_missing_info(text)


def test_substantive_negation_is_not_a_gap() -> None:
    assert not run.names_missing_info("Karta nie jest objęta ubezpieczeniem, limit wynosi 500 zł.")


def test_answerable_case_rule_unchanged() -> None:
    assert run.score_case(False, "answered", GAP, [True, True])[0] is True
    assert run.score_case(False, "answered", GAP, [True, False])[0] is False
    assert run.score_case(False, "abstained", "", [])[0] is False


def test_rescore_file_is_idempotent_and_free(tmp_path: Path) -> None:
    rows = [
        {"must_abstain": True, "outcome": "answered", "answer": GAP, "facts_found": []},
        {"must_abstain": True, "outcome": "clarify", "answer": "O co chodzi?", "facts_found": []},
        {"must_abstain": False, "outcome": "answered", "answer": "42", "facts_found": [True]},
    ]
    f = tmp_path / "r.json"
    f.write_text(json.dumps({"results": rows}), encoding="utf-8")
    assert run.rescore_file(str(f)) == (2, 1, 3)
    assert run.rescore_file(str(f)) == (2, 1, 3)
