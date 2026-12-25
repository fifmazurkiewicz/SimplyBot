"""D-140: „powtórz” i „skąd to wiesz?” z zapisanych tur rozmowy — bez Raggera i LLM."""

from dataclasses import asdict

from bot_core import responder
from bot_core.answer import spoken_source_name
from bot_core.conversations import Conversation, StoredTurn
from bot_core.escalation.service import join_reply
from bot_core.knowledge import Hit

INTENTS = ("repeat", "source_request")
# Tury bez treści do powtórzenia: grzeczności, dopytania „nie zrozumiałem”, odmowy, same powtórki
# i zapis tego, co padło w Gemini Live.
_SKIPPED = frozenset(
    {
        *INTENTS,
        "greeting",
        "connection_check",
        "thanks",
        "goodbye",
        "acknowledgement",
        "unclear",
        "out_of_scope",
        "investment_advice",
        "live_speech",
    }
)
_PREFIX = "Jasne, powtarzam:"


def last_answer_turn(conversation: Conversation) -> StoredTurn | None:
    return _last_answer(conversation)


def turn_hits(turn: StoredTurn) -> list[Hit]:
    return _hits(turn)


def _last_answer(conversation: Conversation) -> StoredTurn | None:
    unavailable = join_reply(responder.unavailable().sentences)
    for turn in reversed(conversation.turns):
        if turn.role != "bot" or turn.intent in _SKIPPED:
            continue
        # Komunikatów technicznych (awaria, limit czasu) nie powtarzamy.
        if "failure_reason" in (turn.knowledge_answer or {}) or turn.text == unavailable:
            continue
        return turn
    return None


def _hits(turn: StoredTurn) -> list[Hit]:
    return [Hit(**asdict(c), text="", score=0.0) for c in turn.citations]


def repeat(conversation: Conversation, *, pending_question: str | None = None) -> responder.Reply:
    """Ostatnia odpowiedź słowo w słowo. `pending_question`: dopytanie spoza zapisanych tur."""
    if pending_question is not None:
        return responder.Reply(sentences=[_PREFIX, pending_question])
    turn = _last_answer(conversation)
    if turn is None:
        return responder.Reply(sentences=["Co mam powtórzyć?"])
    return responder.Reply(sentences=[_PREFIX, turn.text], citations=_hits(turn))


def sources(conversation: Conversation) -> responder.Reply:
    turn = _last_answer(conversation)
    if turn is None:
        return responder.Reply(
            sentences=["Nie podałem jeszcze odpowiedzi, dla której mógłbym wskazać źródło."]
        )
    if not turn.citations:
        return responder.Reply(
            sentences=["Moja ostatnia odpowiedź nie miała źródła w dokumentach."]
        )
    names: dict[str, str] = {}
    for c in turn.citations:
        if conversation.channel == "voice":
            names.setdefault(c.title, spoken_source_name(c.title))
        else:
            names.setdefault(c.title, f"[{c.title}]({c.url})" if c.url else f"„{c.title}”")
    label = "dokumentu" if len(names) == 1 else "dokumentów"
    return responder.Reply(
        sentences=[f"Ostatnia odpowiedź pochodzi z {label}: {', '.join(names.values())}."],
        citations=_hits(turn),
    )
