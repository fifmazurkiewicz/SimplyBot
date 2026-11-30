"""CORE-08: grounded structured answers; source authority remains in local code."""

import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from bot_core import responder
from bot_core.bank_client import PromptSafeResult
from bot_core.knowledge import SearchResult
from bot_core.openrouter import OpenRouterClient, OpenRouterError
from bot_core.persona.masking import redact_for_search
from bot_core.prompts import ANSWER_TEXT, ANSWER_VOICE


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    sentences: list[Annotated[str, Field(min_length=1, max_length=1000)]] = Field(max_length=6)
    sources: list[Annotated[int, Field(ge=0)]] = Field(max_length=3)


class KnowledgeAnswerer:
    def __init__(
        self,
        client: OpenRouterClient,
        *,
        text_prompt: str = ANSWER_TEXT,
        voice_prompt: str = ANSWER_VOICE,
    ) -> None:
        self.client = client
        self.text_prompt = text_prompt
        self.voice_prompt = voice_prompt

    def prompt_for(self, channel: Literal["text", "voice"]) -> str:
        return self.text_prompt if channel == "text" else self.voice_prompt

    def answer(
        self,
        result: SearchResult,
        query: str,
        *,
        channel: Literal["text", "voice"] = "text",
        tool_results: tuple[PromptSafeResult, ...] = (),
    ) -> responder.Reply:
        if result.status == "unavailable":
            return responder.unavailable(ragger_response=result.raw_response)
        if result.status != "ok" or not result.hits:
            return responder.from_knowledge(
                SearchResult(
                    "no_evidence",
                    ragger_trace_id=result.ragger_trace_id,
                    raw_response=result.raw_response,
                )
            )
        payload = {
            "question": redact_for_search(query),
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
                Answer.model_json_schema(),
                self.prompt_for(channel),
                tool_name="answer_knowledge",
            )
            answer = Answer.model_validate(completion.arguments)
            if (
                not answer.sentences
                or not answer.sources
                or any(i >= len(payload["documents"]) for i in answer.sources)
            ):
                raise ValueError
        except (ValidationError, ValueError):
            return responder.from_knowledge(
                SearchResult(
                    "no_evidence",
                    ragger_trace_id=result.ragger_trace_id,
                    raw_response=result.raw_response,
                )
            )
        except OpenRouterError:
            return responder.technical_problem()
        citations = [result.hits[i] for i in dict.fromkeys(answer.sources)]
        sentences = [redact_for_search(s.strip()) for s in answer.sentences if s.strip()]
        if not sentences:
            return responder.from_knowledge(
                SearchResult(
                    "no_evidence",
                    ragger_trace_id=result.ragger_trace_id,
                    raw_response=result.raw_response,
                )
            )
        for hit in citations:
            citation = f"Źródło: {redact_for_search(hit.title)}"
            if channel == "text":
                citation += f", {redact_for_search(hit.locator)}"
            sentences.append(citation + ".")
        return responder.Reply(
            sentences=sentences,
            citations=citations,
            ragger_response=result.raw_response,
            knowledge_answer=answer.model_dump(),
        )
