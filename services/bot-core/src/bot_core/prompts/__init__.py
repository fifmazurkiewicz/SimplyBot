"""Channel-specific system prompts for the knowledge answerer (text chat vs voice IVR)."""

from importlib import resources


def load_prompt(name: str) -> str:
    return resources.files("bot_core.prompts").joinpath(name).read_text("utf-8").strip()


ANSWER_TEXT = load_prompt("answer_text.txt")
ANSWER_VOICE = load_prompt("answer_voice.txt")
