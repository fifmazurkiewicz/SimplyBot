"""Atrapa Decisions API: prawdziwy `DecisionsClassifier`, syntetyczny wybór modelu."""

import json
import time
from collections.abc import Callable

import httpx
from bot_core.classifier import Classification
from bot_core.decisions import DecisionsClient
from bot_core.intent_classifier import CRITERIA, DecisionsClassifier

# (ostatnia wypowiedź, historia) → (intencja, pewność)
Rule = Callable[[str, str], tuple[str, float]]


def decision(choice: str, confidence: float = 0.95) -> httpx.Response:
    answer = {"type": "choice", "choice": choice, "confidence": confidence}
    return httpx.Response(200, json={"answers": {"intent": answer}, "usage": {"cost": 0.001}})


def fake_classifier(
    rule: Rule, *, seen: list[str] | None = None, delay_s: float = 0
) -> DecisionsClassifier:
    def handle(request: httpx.Request) -> httpx.Response:
        time.sleep(delay_s)
        state = json.loads(request.content)["state"]
        if seen is not None:
            seen.append(state)
        history, _, current = state.rpartition("Ostatnia wypowiedź klienta:\n")
        return decision(*rule(current, history))

    transport = httpx.MockTransport(handle)
    return DecisionsClassifier(DecisionsClient("synthetic", CRITERIA, transport=transport))


def classified(text: str, choice: str, confidence: float = 0.95) -> Classification:
    return fake_classifier(lambda current, history: (choice, confidence)).classify(text)
