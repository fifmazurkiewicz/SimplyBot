"""CORE-08: grounded structured answers; source authority remains in local code."""

import dataclasses
import json
import logging
import re
import zlib
from collections.abc import Callable
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from bot_core import responder
from bot_core.bank_client import PromptSafeResult
from bot_core.grounding import ungrounded_numbers
from bot_core.knowledge import Hit, SearchResult, humanize_title
from bot_core.openrouter import OpenRouterClient, OpenRouterError
from bot_core.persona.masking import redact_for_search
from bot_core.prompts import ANSWER_TEXT, ANSWER_VOICE, with_answer_rules

logger = logging.getLogger(__name__)

Channel = Literal["text", "voice"]
PromptLookup = Callable[[Channel], str]


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    sentences: list[Annotated[str, Field(min_length=1, max_length=1000)]] = Field(max_length=6)
    sources: list[Annotated[int, Field(ge=0)]] = Field(max_length=3)
    # F4: niepewność (kilka wariantów w dokumentach, zbyt ogólne pytanie) → dopytanie.
    needs_clarification: bool = False


def answer_schema() -> dict[str, object]:
    schema = Answer.model_json_schema()
    # Strict tool: każde pole obecne na wejściu; domyślne False tylko dla starszych odpowiedzi.
    schema["required"] = list(schema["properties"])
    return schema


def _packaged_prompt(channel: Channel) -> str:
    return ANSWER_TEXT if channel == "text" else ANSWER_VOICE


class KnowledgeAnswerer:
    def __init__(
        self,
        client: OpenRouterClient,
        *,
        prompt_lookup: PromptLookup | None = None,
        text_prompt: str | None = None,
        voice_prompt: str | None = None,
    ) -> None:
        self.client = client
        self._prompt_lookup = prompt_lookup
        self._text_prompt = text_prompt
        self._voice_prompt = voice_prompt

    def prompt_for(self, channel: Channel) -> str:
        if channel == "text" and self._text_prompt is not None:
            return self._text_prompt
        if channel == "voice" and self._voice_prompt is not None:
            return self._voice_prompt
        if self._prompt_lookup is not None:
            return self._prompt_lookup(channel)
        return _packaged_prompt(channel)

    def answer(
        self,
        result: SearchResult,
        query: str,
        *,
        channel: Channel = "text",
        tool_results: tuple[PromptSafeResult, ...] = (),
        system_prompt: str | None = None,
        history: str = "",
    ) -> responder.Reply:
        if result.status == "unavailable":
            return responder.unavailable()
        if result.status != "ok" or not result.hits:
            return responder.from_knowledge(SearchResult("no_evidence"))
        payload = {
            "question": redact_for_search(query),
            # D-115: poprzednie wymiany rozmowy (niezaufane dane) — pytania dopowiadające.
            "conversation": redact_for_search(history),
            "documents": [
                {
                    "source": i,
                    "text": redact_for_search(hit.text),
                    "title": redact_for_search(hit.title),
                    "locator": redact_for_search(hit.locator),
                }
                for i, hit in enumerate(result.hits[:3])
            ],
            "tool_results": [redact_for_search(item.for_prompt) for item in tool_results],
        }
        try:
            completion = self.client.complete(
                json.dumps(payload, ensure_ascii=False),
                answer_schema(),
                with_answer_rules(
                    system_prompt if system_prompt is not None else self.prompt_for(channel)
                ),
                tool_name="answer_knowledge",
            )
            answer = Answer.model_validate(completion.arguments)
            if (
                not answer.sentences
                or (not answer.sources and not answer.needs_clarification)
                or any(i >= len(payload["documents"]) for i in answer.sources)
            ):
                raise ValueError
        except (ValidationError, ValueError):
            return responder.from_knowledge(SearchResult("no_evidence"))
        except OpenRouterError:
            return responder.technical_problem(reason="provider_error")
        sentences = [redact_for_search(s.strip()) for s in answer.sentences if s.strip()]
        if not sentences:
            return responder.from_knowledge(SearchResult("no_evidence"))
        if answer.needs_clarification:
            return _clarification(sentences, answer, result.hits[:3])
        cited = [result.hits[i] for i in dict.fromkeys(answer.sources)]
        if ungrounded_numbers(sentences, (f"{h.title}\n{h.text}" for h in cited)):
            # F2: kwota/liczba spoza cytowanych fragmentów → „nie wiem”, nie zmyślona opłata.
            # Do logu tylko fakt odrzucenia, bez treści odpowiedzi.
            logger.warning("answer rejected: ungrounded number", extra={"stage": "grounding"})
            reply = responder.from_knowledge(SearchResult("no_evidence"))
            return dataclasses.replace(
                reply,
                knowledge_answer={
                    "sentences": list(answer.sentences),
                    "sources": list(dict.fromkeys(answer.sources)),
                    "rejected": "ungrounded_number",
                },
            )
        # Różne chunki mogą wskazywać ten sam dokument/stronę — cytujemy raz.
        citations: list[Hit] = []
        seen_locations: set[tuple[str, str]] = set()
        seen_lines: set[str] = set()
        for i in dict.fromkeys(answer.sources):
            hit = result.hits[i]
            citation = citation_line(
                spoken_source_name(redact_for_search(hit.title))
                if channel == "voice"
                else redact_for_search(hit.title),
                redact_for_search(hit.locator),
                with_locator=channel == "text",
            )
            location = (hit.doc_id, hit.locator)
            if location in seen_locations or citation in seen_lines:
                continue
            seen_locations.add(location)
            seen_lines.add(citation)
            citations.append(hit)
        # Decyzja właściciela: odpowiedź z wiedzy zaczyna się od przypisania źródła, wyliczonego
        # z faktycznie cytowanych dokumentów (nie przez model). Głos czyta samo przypisanie
        # (pierwsze zdanie), bez powtórki „Źródło:” na końcu; czat zachowuje linię z lokalizacją.
        titles = [redact_for_search(h.title) for h in citations]
        attribution = source_attribution(titles, channel)
        count = len(_shown_titles([(t, None) for t in titles], channel))
        links = attribution_links(citations, channel)
        attributed = attribute_sentences(sentences, attribution, plural=count > 1)
        out = attributed  # lokalizację (s. N) pokazują „Źródła” pod odpowiedzią, nie treść
        return responder.Reply(
            sentences=out,
            citations=citations,
            knowledge_answer={
                "sentences": attributed,
                "sources": list(dict.fromkeys(answer.sources)),
                **({"attribution": attribution} if attribution else {}),
                **({"attribution_links": links} if links else {}),
            },
        )


MAX_ATTRIBUTION_TITLES = 2
MAX_VOICE_TITLE_CHARS = 60
# (pojedyncze, mnogie): „dokumentu/dokumentów” — tytuł w cudzysłowie/mianowniku, bez odmiany.
_FORMULAS = (
    ("Na podstawie dokumentu", "Na podstawie dokumentów"),
    ("Powołując się na dokument", "Powołując się na dokumenty"),
)
_FORMULA_STARTS = ("na podstawie", "powołując się na")
_TITLE_SPLIT = re.compile(r"\s+[—–-]\s+|:\s+|;\s+|,\s+|\s+\(")
_TITLE_NUMBERING = re.compile(
    r"^(?:(?:tabela|dział|rozdział|załącznik|aneks|część)(?:\s+nr)?\s+[\dIVXLC]+[.)]?\s*[-—–:.]?\s*)+",
    re.I,
)
# Pierwsze słowo odpowiedzi, którego nie wolno zmniejszać po „Na podstawie X, ”.
_KEEP_CAPITAL = frozenset({"visa", "mastercard", "blik", "apple", "google", "pko", "polska"})


def short_voice_title(title: str) -> str:
    """Tytuł do odczytu: bez slugów, numeracji tabel/działów i max ~60 znaków (pierwszy człon)."""
    text = spoken_source_name(humanize_title(title)).strip()
    stripped = _TITLE_NUMBERING.sub("", text).strip()
    text = stripped or text
    if len(text) > MAX_VOICE_TITLE_CHARS:
        head = _TITLE_SPLIT.split(text, maxsplit=1)[0].strip()
        text = head or text
    if len(text) > MAX_VOICE_TITLE_CHARS:
        cut = text[:MAX_VOICE_TITLE_CHARS].rsplit(" ", 1)[0]
        text = cut or text[:MAX_VOICE_TITLE_CHARS]
    return text.strip(" ,.;:—–-")


def _shown_titles(
    pairs: list[tuple[str, str | None]], channel: Channel
) -> list[tuple[str, str | None]]:
    shown: list[tuple[str, str | None]] = []
    for raw, url in pairs:
        title = short_voice_title(raw) if channel == "voice" else humanize_title(raw).strip()
        if title and title.casefold() not in {t.casefold() for t, _ in shown}:
            shown.append((title, url))
        if len(shown) == MAX_ATTRIBUTION_TITLES:
            break
    return shown


def source_attribution(titles: list[str], channel: Channel) -> str:
    """„Na podstawie A i B” z tytułów faktycznie cytowanych źródeł (max 2, bez powtórzeń)."""
    shown = _shown_titles([(t, None) for t in titles], channel)
    names = [t if channel == "voice" else f"„{t}”" for t, _ in shown]
    return " i ".join(names)


def attribution_links(hits: list[Hit], channel: Channel) -> list[dict[str, str]]:
    """Linki do przypisania w czacie: tytuł (jak w tekście) + `source_url`; głos bez URL."""
    if channel == "voice":
        return []
    shown = _shown_titles([(redact_for_search(h.title), h.url) for h in hits], channel)
    return [{"title": t, "url": u} for t, u in shown if u]


def attribute_sentences(
    sentences: list[str], attribution: str, *, plural: bool = False
) -> list[str]:
    """Wstawia przypisanie na początek pierwszego zdania: „Na podstawie X, <zdanie>”."""
    if not attribution or not sentences:
        return list(sentences)
    first = sentences[0]
    if first.casefold().startswith(_FORMULA_STARTS):
        return list(sentences)
    formula = _FORMULAS[zlib.crc32(first.encode()) % len(_FORMULAS)][int(plural)]
    head = first.split(" ", 1)[0].rstrip(".,;:!?")
    if head.isalpha() and head[1:].islower() and head.casefold() not in _KEEP_CAPITAL:
        first = first[0].lower() + first[1:]
    return [f"{formula} {attribution}, {first}", *sentences[1:]]


_EMPTY_PAGE = re.compile(r"^(?:s|str|strona)\.?$", re.I)


def citation_line(title: str, locator: str, *, with_locator: bool) -> str:
    """„Źródło: tytuł[, s. N]” bez duplikatu tytułu i bez pustego „s.” (brak numeru strony)."""
    line = f"Źródło: {title}"
    if not with_locator:
        return line
    parts: list[str] = []
    for part in (p.strip() for p in locator.split(",")):
        if not part or part.casefold() == title.strip().casefold():
            continue
        if _EMPTY_PAGE.match(part) or part in parts:
            continue
        parts.append(part)
    return f"{line}, {', '.join(parts)}" if parts else line


_SLUG = re.compile(r"^[\w…]+(?:[-_]+[\w…]+)+$")


def spoken_source_name(title: str) -> str:
    """Nazwa źródła do czytania na głos: slug pliku (`karta--regulamin-wydawania-…`) → słowa.

    Zwykły tytuł (ze spacjami) zostaje bez zmian. Slug traci myślniki, skróty (≤3 znaki)
    i uciętą końcówkę; część po `--` (rodzaj dokumentu) idzie pierwsza. Pełny slug zostaje
    w czacie i Debug (`Hit.title`).
    """
    text = title.strip()
    if not _SLUG.match(text):
        return text
    segments = [seg for seg in re.split(r"-{2,}", text.removesuffix(".pdf")) if seg]
    if len(segments) > 1:
        segments = [segments[-1], *segments[:-1]]
    words = [
        w
        for seg in segments
        for w in re.split(r"[-_]+", seg)
        if len(w) > 3 and "…" not in w and w.isalpha()
    ]
    return " ".join(words[:5]) or text


def _clarification(sentences: list[str], answer: Answer, hits: list[Hit]) -> responder.Reply:
    """Pytanie doprecyzowujące z modelu: bez cytatów i bez liczb spoza dokumentów."""
    if ungrounded_numbers(sentences, (f"{h.title}\n{h.text}" for h in hits)):
        logger.warning("clarification rejected: ungrounded number", extra={"stage": "grounding"})
        return responder.from_knowledge(SearchResult("no_evidence"))
    return responder.Reply(
        sentences=sentences,
        knowledge_answer={
            "sentences": list(answer.sentences),
            "sources": list(dict.fromkeys(answer.sources)),
            "needs_clarification": True,
        },
    )
