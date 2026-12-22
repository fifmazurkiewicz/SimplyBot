"""Tekstowy czat z bot-core w terminalu (CORE-11): `uv run --package bot-core bot-core-chat`."""

import asyncio
import sys
from typing import TextIO

from bot_core import responder
from bot_core.answer import KnowledgeAnswerer
from bot_core.app_settings import AppSettingsStore
from bot_core.config import Settings, check_startup
from bot_core.conversations import ConversationStore
from bot_core.escalation import EscalationStore
from bot_core.intent_classifier import create_classifier, create_openrouter_client
from bot_core.knowledge import FakeKnowledgeClient
from bot_core.openrouter import ProcessSpendBudget
from bot_core.persona import load_persona_catalog
from bot_core.turns import TurnDeps, run_turn


def main(
    settings: Settings | None = None, stdin: TextIO = sys.stdin, stdout: TextIO = sys.stdout
) -> int:
    settings = settings or Settings()
    # CLI zawsze FakeKnowledgeClient — nie wymagaj RAGGER_* przy domyślnym http.
    check_startup(settings.model_copy(update={"knowledge_client": "fake"}))
    spend = ProcessSpendBudget(settings.openrouter_daily_spend_limit_usd)
    app_settings = AppSettingsStore(settings.accounts_db_path)
    deps = TurnDeps(
        settings=settings,
        classifier=create_classifier(settings, budget=spend),
        knowledge=FakeKnowledgeClient(),
        escalation_store=EscalationStore(),
        answerer=(
            KnowledgeAnswerer(
                create_openrouter_client(
                    settings, timeout=settings.timeout_first_sentence_s, budget=spend
                ),
                prompt_lookup=lambda channel: app_settings.get_prompt(channel)[0],
            )
            if settings.classifier_backend == "openrouter"
            else None
        ),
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
