"""Port wiedzy (ADR 0001 §3) i fałszywy klient na fixture'ach (D-85).

Pola `SearchResult` są zakładane do czasu kontraktu `/search` z ADR Raggera.
"""

import json
import re
from dataclasses import dataclass, field
from importlib import resources
from typing import Literal, Protocol

SearchStatus = Literal["ok", "no_evidence", "unavailable"]


@dataclass(frozen=True)
class Hit:
    doc_id: str
    title: str
    text: str
    locator: str
    score: float


@dataclass(frozen=True)
class SearchResult:
    status: SearchStatus
    hits: list[Hit] = field(default_factory=list)
    ragger_trace_id: str | None = None


class KnowledgeClient(Protocol):
    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult: ...


_WORD = re.compile(r"\w+")
MIN_MATCHING_KEYWORDS = 2


def words(text: str) -> set[str]:
    return {w.lower() for w in _WORD.findall(text)}


@dataclass(frozen=True)
class _Document:
    doc_id: str
    title: str
    text: str
    locator: str
    group: str
    keywords: frozenset[str]


class FakeKnowledgeClient:
    """Wyszukuje po słowach kluczowych w fikcyjnych dokumentach z pakietu."""

    def __init__(self, documents: list[_Document] | None = None) -> None:
        self._documents = documents if documents is not None else _load_fixture()

    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult:
        query_words = words(query)
        scored = [
            (len(doc.keywords & query_words), doc) for doc in self._documents if doc.group in groups
        ]
        hits = [
            Hit(doc.doc_id, doc.title, doc.text, doc.locator, float(score))
            for score, doc in sorted(scored, key=lambda pair: -pair[0])
            if score >= MIN_MATCHING_KEYWORDS
        ][:top_k]
        return SearchResult(status="ok" if hits else "no_evidence", hits=hits)


def _load_fixture() -> list[_Document]:
    raw = resources.files("bot_core.fixtures").joinpath("knowledge.json").read_text("utf-8")
    return [
        _Document(
            doc_id=d["doc_id"],
            title=d["title"],
            text=d["text"],
            locator=d["locator"],
            group=d["group"],
            keywords=frozenset(k.lower() for k in d["keywords"]),
        )
        for d in json.loads(raw)
    ]
