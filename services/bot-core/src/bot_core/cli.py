"""Tekstowy czat z bot-core w terminalu (CORE-11): `uv run --package bot-core bot-core-chat`."""

import asyncio
import sys
from typing import TextIO

from bot_core import responder
from bot_core.classifier import StubClassifier
from bot_core.config import Settings, check_startup
from bot_core.conversations import ConversationStore
from bot_core.escalation import EscalationStore
from bot_core.knowledge import FakeKnowledgeClient
from bot_core.persona import load_persona_catalog
from bot_core.turns import TurnDeps, run_turn


def main(
    settings: Settings | None = None, stdin: TextIO = sys.stdin, stdout: TextIO = sys.stdout
) -> int:
    settings = settings or Settings()
    check_startup(settings)
    deps = TurnDeps(
        settings=settings,
        classifier=StubClassifier(),
        knowledge=FakeKnowledgeClient(),
        escalation_store=EscalationStore(),
    )
    return asyncio.run(_chat(deps, stdin, stdout))


async def _chat(deps: TurnDeps, stdin: TextIO, stdout: TextIO) -> int:
    persona_id = load_persona_catalog().default.id
    conversation = ConversationStore().create(
        "text", persona_id=persona_id, profile_id=None, owner_account_id="cli"
    )
    print(f"Bot: {responder.GREETING}", file=stdout)
    for line in stdin:
        text = line.strip()[:2000]
        if not text:
            continue
        async for event in run_turn(conversation, text, deps):
            if event.kind in ("sentence", "filler"):
                print(f"Bot: {event.text}", file=stdout, flush=True)
            elif event.kind == "final" and event.citations:
                print(
                    "     [" + "; ".join(f"{c.title}, {c.locator}" for c in event.citations) + "]",
                    file=stdout,
                )
        if conversation.ended:
            break
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
