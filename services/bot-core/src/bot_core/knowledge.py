"""Port wiedzy (ADR 0001 §3) i fałszywy klient na fixture'ach (D-85).

Pola `SearchResult` są zakładane do czasu kontraktu `/search` z ADR Raggera.
"""

import json
import re
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from importlib import resources
from typing import Any, Literal, Protocol

SearchStatus = Literal["ok", "no_evidence", "unavailable"]
SearchErrorCode = Literal[
    "invalid_request",
    "provider_response",
    "timeout",
    "http_5xx",
    "http_401",
    "http_403",
]


_SLUG_TITLE = re.compile(r"^[^\s]+$")
_DOC_EXT = re.compile(r"\.(pdf|docx)$", re.I)


def humanize_title(raw: str) -> str:
    """Fallback tytułu (starszy Ragger bez `title`): slug/nazwa pliku → czytelne słowa.

    Tytuł ze spacjami zostaje bez zmian. `karta--regulamin_wydawania.pdf` →
    `Karta — regulamin wydawania`. Nigdy nie zwraca pustego napisu dla niepustego wejścia.
    """
    text = _DOC_EXT.sub("", raw.strip())
    if not text or not _SLUG_TITLE.match(text) or not re.search(r"[-_]", text):
        return raw.strip()
    parts = [" ".join(w for w in re.split(r"[-_]+", seg) if w) for seg in re.split(r"-{2,}", text)]
    out = " — ".join(p for p in parts if p)
    return (out[:1].upper() + out[1:]) if out else raw.strip()


# Próg P(tak) filtra Gemini Decisions dla zapytań SimplyBota (decyzja właściciela, bez UI).
# Kontrakt Raggera 3.1.0 (D-141): pozostałe pola `pipeline` przyjmują wartości domyślne,
# takie same jak przy braku `pipeline`. Starszy Ragger odrzuca to pole (422).
# To Decisions z tym progiem rozstrzyga, czy dokument odpowiada na pytanie.
DECISION_THRESHOLD = 0.55
# D-145 (Ragger PR #296): ten sam kontrakt co /v1/search, ale Ragger nie przepisuje pytania
# drugi raz przez LLM — robi to SimplyBot (D-110). Bez fallbacku na stary endpoint.
SEARCH_PATH = "/v1/simplybot/search"


@dataclass(frozen=True)
class Hit:
    doc_id: str
    title: str
    text: str
    locator: str
    score: float
    # RG-CITATION-SCHEMA (Ragger /v1/search): pola strukturalne cytatu. Opcjonalne, bo starsze
    # odpowiedzi i atrapa wiedzy ich nie mają; `locator` (source.label) służy tylko do wyświetlania.
    chunk_id: str | None = None
    page: int | None = None
    page_end: int | None = None
    section: str | None = None
    content_hash: str | None = None  # SHA-256 treści fragmentu: wersja cytowanego tekstu
    url: str | None = None
    # P(tak) z filtra Decisions Raggera; None = dokument niezweryfikowany.
    p_yes: float | None = None


@dataclass(frozen=True)
class SearchResult:
    status: SearchStatus
    hits: list[Hit] = field(default_factory=list)
    ragger_trace_id: str | None = None
    # Pełna odpowiedź Raggera (lub syntetyczna z Fake) — podgląd operatorski.
    raw_response: dict[str, Any] | None = None
    # Bezpieczny kod diagnostyczny adaptera; nigdy treść wyjątku ani odpowiedzi dostawcy.
    error: SearchErrorCode | None = None


class KnowledgeClient(Protocol):
    async def search(
        self, query: str, *, groups: list[str], top_k: int, trace_id: str
    ) -> SearchResult: ...


_WORD = re.compile(r"\w+")
MIN_MATCHING_KEYWORDS = 2
# Additional signals from the catalog's retrieval mapping table. They are
# fallbacks: generic savings/currency wording must not override a named ROR.
_PRODUCT_ALIASES = {
    "pko_konto_dla_mlodych": ("studenckie",),
    "pko_konto_za_zero": ("konto zero",),
}
_PRODUCT_SIGNALS = {
    "rachunek_oszczednosciowy_plus": ("konto oszczędnościowe", "oszczędnościowe"),
    "rachunek_walutowy_toip": ("euro", "walutowe", "zagraniczny przelew walutowy"),
}


@dataclass(frozen=True)
class Product:
    name: str
    aliases: tuple[str, ...]


@lru_cache(maxsize=1)
def products_catalog() -> dict[str, Product]:
    """Packaged snapshot of docs/products-catalog.md; no runtime docs dependency."""
    raw = resources.files("bot_core.fixtures").joinpath("products.json").read_text("utf-8")
    return {
        row["product_id"]: Product(row["name"], tuple(row["aliases"])) for row in json.loads(raw)
    }


def _product_words(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold().replace("ł", "l"))
    return " ".join(_WORD.findall("".join(ch for ch in text if not unicodedata.combining(ch))))


def resolve_product_id(utterance: str) -> str | None:
    """Whole aliases only; a longer overlapping phrase disambiguates a short one.

    Multiple independent products or a shared alias (e.g. platinum) are ambiguous.
    A channel mention is secondary when a concrete product is present. Signals such as
    „euro” never resolve a product (D-106) — see `product_hint`.
    """
    text = _product_words(utterance)
    matches = [
        (match.start(), match.end(), product_id)
        for product_id, product in products_catalog().items()
        for alias in (*product.aliases, product.name, *_PRODUCT_ALIASES.get(product_id, ()))
        for match in re.finditer(r"\b" + re.escape(_product_words(alias)) + r"\b", text)
    ]
    ids = {
        product_id
        for start, end, product_id in matches
        if not any(
            other_start <= start and end <= other_end and (other_start, other_end) != (start, end)
            for other_start, other_end, _ in matches
        )
    }
    if len(ids) > 1:
        ids.discard("bankowosc_elektroniczna")
    return next(iter(ids)) if len(ids) == 1 else None


def product_hint(utterance: str) -> str | None:
    """D-106: sygnał („euro”, „oszczędnościowe”) to najwyżej podpowiedź w dopytaniu."""
    if resolve_product_id(utterance) is not None:
        return None
    text = _product_words(utterance)
    hints = {
        product_id
        for product_id, aliases in _PRODUCT_SIGNALS.items()
        if any(re.search(r"\b" + re.escape(_product_words(a)) + r"\b", text) for a in aliases)
    }
    return next(iter(hints)) if len(hints) == 1 else None


def product_query(query: str, product_id: str | None) -> str:
    """Only a catalog name can enrich a query; unknown IDs add no arbitrary text."""
    product = products_catalog().get(product_id or "")
    return f"{query} — {product.name}" if product else query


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
        raw = {
            "trace_id": trace_id,
            "query_class": "retrieve" if hits else "refuse",
            "abstain": not bool(hits),
            "client": "fake",
            "results": [
                {
                    "doc_id": hit.doc_id,
                    "title": hit.title,
                    "text": hit.text,
                    "score": hit.score,
                    "source": {"label": hit.locator},
                }
                for hit in hits
            ],
        }
        return SearchResult(
            status="ok" if hits else "no_evidence",
            hits=hits,
            ragger_trace_id=trace_id,
            raw_response=raw,
        )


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
