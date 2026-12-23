"""CORE-08: grounded structured answers; source authority remains in local code."""

import dataclasses
import json
import logging
import re
from collections.abc import Callable
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from bot_core import responder
from bot_core.bank_client import PromptSafeResult
from bot_core.grounding import ungrounded_numbers
from bot_core.knowledge import Hit, SearchResult
from bot_core.openrouter import OpenRouterClient, OpenRouterError, OpenRouterTimeout
from bot_core.persona.masking import redact_for_search, redact_pii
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
    # Jedno zdanie dla operatora, czemu model odmawia/dopytuje; nigdy nie trafia do klienta.
    reason: Annotated[str, Field(max_length=300)] = ""


def answer_schema() -> dict[str, object]:
    schema = Answer.model_json_schema()
    # Strict tool: każde pole obecne na wejściu; domyślne False tylko dla starszych odpowiedzi.
    schema["required"] = list(schema["properties"])
    return schema


DEFAULT_MAX_DOCS = 10
# Tokeny rozumowania wchodzą w limit: przy 1024 odpowiedź z tabeli opłat urywała się (`length`).
ANSWER_MAX_TOKENS = 4096
DEFAULT_MAX_CONTEXT_CHARS = 30000


def _trace(
    passed: list[Hit],
    *,
    abstain_reason: str | None,
    detail: str | None = None,
    answer: Answer | None = None,
    rejected: list[str] | None = None,
) -> dict[str, object]:
    """Sekcja `answer` śladu Debug: surowy wynik modelu i kategoria odmowy (bez sekretów)."""
    trace: dict[str, object] = {
        "abstain_reason": abstain_reason,
        "detail": detail,
        "documents": [h.title for h in passed],
    }
    if answer is not None:
        trace["model"] = {
            "sentences": list(answer.sentences),
            "sources": [
                {"index": i, "title": passed[i].title, "locator": passed[i].locator}
                for i in dict.fromkeys(answer.sources)
                if i < len(passed)
            ],
            "needs_clarification": answer.needs_clarification,
            "reason": answer.reason,
        }
    if rejected:
        trace["rejected_sentences"] = rejected
    return trace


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
        max_docs: int = DEFAULT_MAX_DOCS,
        max_context_chars: int = DEFAULT_MAX_CONTEXT_CHARS,
    ) -> None:
        self.client = client
        self.max_docs = max_docs
        self.max_context_chars = max_context_chars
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

    def _passed_hits(self, result: SearchResult) -> list[Hit]:
        """Dokumenty dla modelu: do `max_docs`, w limicie znaków; pierwszy zawsze zostaje."""
        passed: list[Hit] = []
        used = 0
        for hit in result.hits[: self.max_docs]:
            size = len(hit.text) + len(hit.title) + len(hit.locator)
            if passed and used + size > self.max_context_chars:
                break
            passed.append(hit)
            used += size
        return passed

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
            return dataclasses.replace(
                responder.unavailable(),
                answer_trace=_trace(
                    [], abstain_reason="provider_error", detail="knowledge_unavailable"
                ),
            )
        if result.status != "ok" or not result.hits:
            return dataclasses.replace(
                responder.from_knowledge(SearchResult("no_evidence")),
                answer_trace=_trace([], abstain_reason="no_hits"),
            )
        passed = self._passed_hits(result)
        payload = {
            "question": redact_for_search(query),
            # D-115: poprzednie wymiany rozmowy (niezaufane dane) — pytania dopowiadające.
            "conversation": redact_for_search(history),
            "documents": [
                {
                    "source": i,
                    "text": redact_for_search(hit.text, keep_urls=True),
                    # Głos: model kopiuje `title` dosłownie, więc dostaje od razu krótką nazwę.
                    "title": redact_for_search(
                        spoken_source_name(hit.title) if channel == "voice" else hit.title
                    ),
                    "locator": redact_for_search(hit.locator),
                    **({"source_url": hit.url} if hit.url else {}),
                }
                for i, hit in enumerate(passed)
            ],
            "tool_results": [redact_for_search(item.for_prompt) for item in tool_results],
        }
        answer: Answer | None = None
        try:
            completion = self.client.complete(
                json.dumps(payload, ensure_ascii=False),
                answer_schema(),
                with_answer_rules(
                    system_prompt if system_prompt is not None else self.prompt_for(channel)
                ),
                tool_name="answer_knowledge",
                # Pola są już zredagowane osobno; drugi przebieg nie może psuć `source_url`.
                keep_urls=True,
                max_tokens=ANSWER_MAX_TOKENS,
            )
            answer = Answer.model_validate(completion.arguments)
        except ValidationError:
            return dataclasses.replace(
                responder.from_knowledge(SearchResult("no_evidence")),
                answer_trace=_trace(
                    passed, abstain_reason="guard_rejected", detail="invalid_output"
                ),
            )
        except OpenRouterError as exc:
            code = "timeout" if isinstance(exc, OpenRouterTimeout) else "provider_error"
            return dataclasses.replace(
                responder.technical_problem(reason="provider_error"),
                answer_trace=_trace(passed, abstain_reason=code),
            )
        if not any(s.strip() for s in answer.sentences) and not answer.sources:
            # Model uznał, że dokumenty nie odpowiadają na pytanie (puste sentences/sources).
            return dataclasses.replace(
                responder.from_knowledge(SearchResult("no_evidence")),
                answer_trace=_trace(passed, abstain_reason="model_declined", answer=answer),
            )
        if (
            not answer.sentences
            or (not answer.sources and not answer.needs_clarification)
            or any(i >= len(passed) for i in answer.sources)
        ):
            return dataclasses.replace(
                responder.from_knowledge(SearchResult("no_evidence")),
                answer_trace=_trace(
                    passed, abstain_reason="guard_rejected", detail="invalid_sources", answer=answer
                ),
            )
        sentences = [redact_pii(s.strip(), keep_urls=True) for s in answer.sentences if s.strip()]
        if not sentences:
            return dataclasses.replace(
                responder.from_knowledge(SearchResult("no_evidence")),
                answer_trace=_trace(passed, abstain_reason="model_declined", answer=answer),
            )
        if answer.needs_clarification:
            return _clarification(sentences, answer, passed)
        if ungrounded_numbers(
            sentences,
            # Strażnik liczy na wszystkich przekazanych dokumentach (nie tylko cytowanych).
            (f"{h.title}\n{h.text}" for h in passed),
            (h.url for h in passed if h.url),
        ):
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
                answer_trace=_trace(
                    passed,
                    abstain_reason="guard_rejected",
                    detail="ungrounded_number",
                    answer=answer,
                    rejected=list(answer.sentences),
                ),
            )
        # Różne chunki mogą wskazywać ten sam dokument/stronę — cytujemy raz.
        citations: list[Hit] = []
        seen_locations: set[tuple[str, str]] = set()
        seen_lines: set[str] = set()
        for i in dict.fromkeys(answer.sources):
            hit = passed[i]
            citation = citation_line(
                redact_for_search(hit.title),
                redact_for_search(hit.locator),
                with_locator=channel == "text",
            )
            location = (hit.doc_id, hit.locator)
            if location in seen_locations or citation in seen_lines:
                continue
            seen_locations.add(location)
            seen_lines.add(citation)
            citations.append(hit)
            if channel == "text":
                sentences.append(citation + ".")
        return responder.Reply(
            sentences=sentences,
            citations=citations,
            knowledge_answer={
                "sentences": list(answer.sentences),
                "sources": list(dict.fromkeys(answer.sources)),
            },
            answer_trace=_trace(passed, abstain_reason=None, answer=answer),
        )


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


_MARKDOWN_LINK = re.compile(r"\[([^\]\n]+)\]\(https?://[^\s)]+\)")
_SPOKEN_URL = re.compile(r"\s*\(?https?://[^\s)]*[^\s).,;:!?]\)?")
_MAX_SPOKEN_WORDS = 6
_DANGLING = {"i", "oraz", "w", "z", "ze", "dla", "do", "od", "o", "na", "po", "przez", "–", "-"}


def speakable(reply: responder.Reply, titles: list[str]) -> responder.Reply:
    """Odpowiedź do przeczytania na głos: bez linii „Źródło:”, linków i pełnych tytułów.

    Cytaty zostają w `citations` (czat i Debug).
    """
    sentences: list[str] = []
    for sentence in reply.sentences:
        if sentence.startswith("Źródło:"):
            continue
        spoken = _SPOKEN_URL.sub("", _MARKDOWN_LINK.sub(r"\1", sentence))
        for title in sorted(set(titles), key=len, reverse=True):
            if title.strip():
                spoken = spoken.replace(title.strip(), spoken_source_name(title))
        sentences.append(spoken)
    return dataclasses.replace(reply, sentences=sentences)


_SLUG = re.compile(r"^[\w…]+(?:[-_]+[\w…]+)+$")


def spoken_source_name(title: str) -> str:
    """Nazwa źródła do czytania na głos: slug pliku (`karta--regulamin-wydawania-…`) → słowa.

    Zwykły tytuł (ze spacjami) jest skracany do pierwszych słów. Slug traci myślniki,
    skróty (≤3 znaki) i uciętą końcówkę; część po `--` (rodzaj dokumentu) idzie pierwsza.
    Pełny slug zostaje
    w czacie i Debug (`Hit.title`).
    """
    text = title.strip()
    if not _SLUG.match(text):
        words = text.split()
        if len(words) <= _MAX_SPOKEN_WORDS:
            return text
        words = words[:_MAX_SPOKEN_WORDS]
        while len(words) > 1 and words[-1].casefold() in _DANGLING:
            words.pop()
        return " ".join(words).rstrip(",;:(")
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
    if ungrounded_numbers(
        sentences, (f"{h.title}\n{h.text}" for h in hits), (h.url for h in hits if h.url)
    ):
        logger.warning("clarification rejected: ungrounded number", extra={"stage": "grounding"})
        return dataclasses.replace(
            responder.from_knowledge(SearchResult("no_evidence")),
            answer_trace=_trace(
                hits,
                abstain_reason="guard_rejected",
                detail="ungrounded_number",
                answer=answer,
                rejected=list(answer.sentences),
            ),
        )
    return responder.Reply(
        sentences=sentences,
        knowledge_answer={
            "sentences": list(answer.sentences),
            "sources": list(dict.fromkeys(answer.sources)),
            "needs_clarification": True,
        },
        answer_trace=_trace(hits, abstain_reason="clarify", answer=answer),
    )
