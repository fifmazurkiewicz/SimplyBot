"""Wczytanie scenariusza EVAL-01 (markdown) do postaci dla symulowanego rozmówcy.

Rozmówca dostaje tylko personę, cel i pierwszą wypowiedź użytkownika. Oczekiwanego
zachowania bota (przebieg, kryteria) NIE przekazujemy modelowi.
"""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

Outcome = Literal["goal_achieved", "escalated", "failed"]

SCENARIO_DIR = Path(__file__).resolve().parents[4] / "datasets" / "scenarios"
# Oczekiwany wynik wg sekcji „Cel” (SC-04/05 kończą eskalacją; SC-06 saldo → goal).
EXPECTED: dict[str, Outcome] = {
    "SC-01": "goal_achieved",
    "SC-02": "goal_achieved",
    "SC-03": "goal_achieved",
    "SC-04": "escalated",
    "SC-05": "escalated",
    "SC-06": "goal_achieved",
}
_FILE = re.compile(r"^(\d{2})-.+\.md$")
_PERSONA = re.compile(r"\*\*Persona:\*\*\s*(.+?)\s*\*\*(?:Cel|Trasa):\*\*", re.S)
_GOAL = re.compile(r"\*\*Cel:\*\*\s*(.+?)(?:\n\s*\n|\n\*\*)", re.S)
_FIRST = re.compile(r"^1\.\s*Użytkownik:\s*„(.+?)”", re.M | re.S)
_TITLE = re.compile(r"^#\s*(SC-\d+)\s*—\s*(.+)$", re.M)


@dataclass(frozen=True)
class Scenario:
    scenario_id: str
    title: str
    persona: str
    goal: str
    opening: str
    expected: Outcome


def _flat(text: str) -> str:
    return " ".join(text.split())


def parse_scenario(text: str) -> Scenario:
    title = _TITLE.search(text)
    persona = _PERSONA.search(text)
    goal = _GOAL.search(text)
    first = _FIRST.search(text)
    if not (title and persona and goal and first):
        raise ValueError("scenario missing title, persona, goal or first user line")
    scenario_id = title.group(1)
    if scenario_id not in EXPECTED:
        raise ValueError(f"unknown scenario id {scenario_id}")
    return Scenario(
        scenario_id=scenario_id,
        title=_flat(title.group(2)),
        persona=_flat(persona.group(1)),
        goal=_flat(goal.group(1)),
        opening=_flat(first.group(1)),
        expected=EXPECTED[scenario_id],
    )


def load_scenarios(directory: Path = SCENARIO_DIR) -> list[Scenario]:
    files = sorted(p for p in directory.iterdir() if _FILE.match(p.name))
    return [parse_scenario(p.read_text(encoding="utf-8")) for p in files]


def load_scenario(scenario_id: str, directory: Path = SCENARIO_DIR) -> Scenario:
    """Jeden scenariusz po id (np. SC-03) — cienki przebieg EVAL-02."""
    for scenario in load_scenarios(directory):
        if scenario.scenario_id == scenario_id:
            return scenario
    raise ValueError(f"unknown scenario id {scenario_id}")
