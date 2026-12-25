"""Channel-specific system prompts for the knowledge answerer (text chat vs voice IVR)."""

from importlib import resources


def load_prompt(name: str) -> str:
    return resources.files("bot_core.prompts").joinpath(name).read_text("utf-8").strip()


ANSWER_TEXT = load_prompt("answer_text.txt")
ANSWER_VOICE = load_prompt("answer_voice.txt")
REFORMAT_PROMPT = load_prompt("reformat.txt")
# F4: zasady niepewności doklejane do każdego promptu odpowiedzi (domyślnego, admina,
# profilu głosu) — edycja stylu w panelu nie może ich wyłączyć.
ANSWER_RULES = load_prompt("answer_rules.txt")
# D-143: przypisanie źródła w treści tylko w czacie; głos nie czyta źródeł i mówi krótko.
ANSWER_RULES_BY_CHANNEL = {
    "text": load_prompt("answer_rules_text.txt"),
    "voice": load_prompt("answer_rules_voice.txt"),
}


def with_answer_rules(prompt: str, channel: str | None = None) -> str:
    rules = ANSWER_RULES
    if channel in ANSWER_RULES_BY_CHANNEL:
        rules = f"{rules}\n\n{ANSWER_RULES_BY_CHANNEL[channel]}"
    return f"{prompt.strip()}\n\n{rules}"
