"""SB-voice-answer-quality: „jak zrobić X” to wiedza, nie akcja; kontekst przepisania pytania."""

import dataclasses

import pytest
from bot_core import products
from bot_core.classifier import Classification

from .test_dialog_context import Dialog


class ActionClassifier:
    """Jak LLM, który „jak odblokować konto” myli z akcją access_blocked (brak flow)."""

    def classify(self, text: str) -> Classification:
        return Classification(intent="access_blocked", route="action")


class RecordingRewriter:
    timeout_s = 1.0
    model = None

    def __init__(self) -> None:
        self.contexts: list[list[tuple[str, str]]] = []

    def rewrite_checked(self, question, context, product):  # type: ignore[no-untyped-def]
        self.contexts.append(list(context))
        return question, None


@pytest.mark.parametrize(
    "text",
    [
        "W jaki sposób mogę odblokować konto?",
        "Jak odblokować konto?",
        "a jak to zrobić w aplikacji?",
        "Co mam zrobić, żeby odblokować dostęp?",
    ],
)
def test_howto_question_is_detected(text: str) -> None:
    assert products.is_howto_question(text)


@pytest.mark.parametrize("text", ["Odblokuj konto", "Proszę o saldo", "jakoś nie mogę wejść"])
def test_commands_are_not_howto(text: str) -> None:
    assert not products.is_howto_question(text)


def test_howto_unblock_goes_to_ragger_not_unsupported_action() -> None:
    dialog = Dialog()
    dialog.deps = dataclasses.replace(dialog.deps, classifier=ActionClassifier())
    reply = dialog.say("W jaki sposób mogę odblokować konto?")
    assert "jeszcze nie obsługuję" not in reply
    assert dialog.knowledge.queries == ["W jaki sposób mogę odblokować konto?"]


def test_unblock_command_is_not_sent_to_ragger() -> None:
    dialog = Dialog()
    dialog.deps = dataclasses.replace(dialog.deps, classifier=ActionClassifier())
    dialog.say("Odblokuj moje konto")
    assert dialog.knowledge.queries == []


def test_rewrite_context_skips_live_speech_duplicates() -> None:
    dialog = Dialog()
    rewriter = RecordingRewriter()
    dialog.deps = dataclasses.replace(
        dialog.deps,
        classifier=ActionClassifier(),
        query_rewriter=rewriter,  # type: ignore[arg-type]
    )
    dialog.say("Jak odblokować konto?")
    dialog.conv.add_stored_turn("user", "duplikat STT", intent="live_speech")
    dialog.conv.add_stored_turn("bot", "duplikat TTS", intent="live_speech")
    dialog.say("W jaki sposób mogę to wyklikać w aplikacji?")
    context = rewriter.contexts[-1]
    assert [role for role, _ in context] == ["user", "bot"]
    assert context[0][1] == "Jak odblokować konto?"
    assert all("duplikat" not in text for _, text in context)


# --- SB-voice-followup-context / SB-voice-source-speech ---------------------------------------
from bot_core.answer import spoken_source_name  # noqa: E402
from bot_core.conversations import Conversation  # noqa: E402
from bot_core.turns import _merge_followup  # noqa: E402


def _conv(previous: str) -> Conversation:
    conv = Conversation("c1", "voice", "persona", None, owner_account_id="owner")
    conv.add_stored_turn("user", previous)
    conv.add_stored_turn("bot", "Odpowiedź.")
    return conv


@pytest.mark.parametrize(
    ("followup", "expected"),
    [
        ("Dobra, a w aplikacji mobilnej?", "Jak zablokować kartę w aplikacji mobilnej?"),
        ("a w oddziale?", "Jak zablokować kartę w oddziale?"),
        ("A jak przez infolinię?", "Jak zablokować kartę przez infolinię?"),
        ("a ile to trwa?", "Jak zablokować kartę ile to trwa?"),
        ("a tam?", "Jak zablokować kartę tam?"),
    ],
)
def test_followup_is_merged_with_previous_client_question(followup: str, expected: str) -> None:
    conv = _conv("Jak zablokować kartę?")
    conv.add_stored_turn("user", followup)
    merged = _merge_followup(followup, conv)
    assert merged is not None
    assert merged.startswith("Jak zablokować kartę")
    assert merged == expected


@pytest.mark.parametrize(
    "standalone",
    ["Ile kosztuje przelew natychmiastowy do innego banku?", "Chcę zmienić limit karty"],
)
def test_standalone_question_is_not_merged(standalone: str) -> None:
    conv = _conv("Jak zablokować kartę?")
    conv.add_stored_turn("user", standalone)
    assert _merge_followup(standalone, conv) is None


def test_followup_without_previous_question_is_not_merged() -> None:
    conv = Conversation("c1", "voice", "persona", None, owner_account_id="owner")
    conv.add_stored_turn("user", "a w aplikacji?")
    assert _merge_followup("a w aplikacji?", conv) is None


def test_slug_source_is_spoken_as_words_and_plain_title_untouched() -> None:
    spoken = spoken_source_name("karta-kredytowa-mastercard-pla--regulamin-wydawania-…")
    assert spoken.startswith("regulamin wydawania")
    assert "-" not in spoken and "…" not in spoken and "pla" not in spoken.split()
    assert spoken_source_name("Regulamin kart kredytowych") == "Regulamin kart kredytowych"
