"""Kontekst produktu w rozmowie: `product_id` z docs/products-catalog.md.

Deklaracja „moje konto to konto dla młodych” albo wzmianka o produkcie zapisuje
`product_id` w sesji; zapytanie do Raggera dostaje nazwę handlową (tytuły chunków
nie zawierają nazwy produktu, tylko slug pliku).
"""

import dataclasses
import json
import re
import unicodedata
from dataclasses import dataclass
from importlib import resources

from bot_core.knowledge import Hit, SearchResult, resolve_product_id

# Aliasy zbyt ogólne, żeby ustawiać produkt sesji (np. „auto”, „logowanie”).
_GENERIC_ALIASES = frozenset({"auto", "waluta", "logowanie", "aplikacja mobilna"})
_WORD = re.compile(r"\w+")
_GENERIC_DEBIT_CARD = "karty_debetowe_toip"
# Typ „kanał” (bankowość elektroniczna) nie jest kontem, do którego pasuje taryfa.
_NON_ACCOUNT_TYPES = frozenset({"kanał"})
_CUES = (
    "moje konto to",
    "moj rachunek to",
    "moje to",
    "korzystam z",
    "posiadam",
    "mam",
    "konto to",
)
_FILLER = frozenset(
    {"konto", "rachunek", "to", "jest", "moje", "moj", "mam", "u", "w", "z", "pko", "bp", "na"}
)


@dataclass(frozen=True)
class Product:
    product_id: str
    name: str
    aliases: tuple[str, ...]
    doc_ids: tuple[str, ...]
    toip_table: int | None
    type: str

    @property
    def query_hint(self) -> str:
        table = f"TOiP tabela {self.toip_table} " if self.toip_table else ""
        return f"{table}{self.name}"


def _norm(text: str) -> str:
    folded = text.lower().replace("ł", "l")
    stripped = "".join(
        c for c in unicodedata.normalize("NFKD", folded) if not unicodedata.combining(c)
    )
    return " ".join(_WORD.findall(stripped))


def _load() -> dict[str, Product]:
    raw = resources.files("bot_core.fixtures").joinpath("products.json").read_text("utf-8")
    return {
        p["product_id"]: Product(
            p["product_id"],
            p["name"],
            tuple(p["aliases"]),
            tuple(p["doc_ids"]),
            p["toip_table"],
            p["type"],
        )
        for p in json.loads(raw)
    }


PRODUCTS = _load()
_ALIASES: list[tuple[str, str]] = sorted(
    {
        (_norm(alias), p.product_id)
        for p in PRODUCTS.values()
        if p.type not in _NON_ACCOUNT_TYPES
        for alias in (*p.aliases, p.name)
        if _norm(alias) not in _GENERIC_ALIASES
    },
    key=lambda pair: -len(pair[0]),
)


@dataclass(frozen=True)
class Mention:
    product: Product
    pure_declaration: bool  # sama deklaracja, bez pytania do bota


def detect(text: str) -> Mention | None:
    """Produkt wspomniany w wypowiedzi; niejednoznaczność (kilka produktów) → None."""
    norm = f" {_norm(text)} "
    found: set[str] = set()
    rest = norm
    for alias, product_id in _ALIASES:  # najdłuższe aliasy pierwsze
        needle = f" {alias} "
        if needle in rest:
            found.add(product_id)
            rest = rest.replace(needle, " ")
    if not found:
        # Sygnały z tabeli mapowania katalogu („euro”, „studenckie”): produkt bez deklaracji.
        signal = resolve_product_id(text)
        product = PRODUCTS.get(signal or "")
        if product is None or product.type in _NON_ACCOUNT_TYPES:
            return None
        return Mention(product, pure_declaration=False)
    if len(found) == 2 and _GENERIC_DEBIT_CARD in found:
        # „karta debetowa do Konta za Zero”: konto rozstrzyga; ogólna karta to nie drugi produkt.
        found.discard(_GENERIC_DEBIT_CARD)
    if len(found) != 1:
        return None
    declared = any(f" {cue} " in norm for cue in _CUES)
    for cue in _CUES:
        rest = rest.replace(f" {cue} ", " ")
    residual = [w for w in rest.split() if w not in _FILLER]
    return Mention(PRODUCTS[found.pop()], pure_declaration=declared and not residual)


def acknowledge(product: Product) -> list[str]:
    return [f"Rozumiem, chodzi o {product.name}.", "W czym mogę pomóc?"]


def augment_query(query: str, product: Product | None) -> str:
    # Klasyfikator mógł już dołączyć nazwę produktu z bieżącej wypowiedzi.
    if product is None:
        return query
    if product.name in query:
        return f"TOiP tabela {product.toip_table} {query}" if product.toip_table else query
    return f"{product.query_hint} {query}"


def prefer_product_hits(result: SearchResult, product: Product | None) -> SearchResult:
    """Zostawia trafienia z dokumentów produktu, jeśli są; inaczej nie zmienia wyniku."""
    if product is None or not product.doc_ids or not result.hits:
        return result
    own = [h for h in result.hits if _is_product_doc(h, product)]
    if not own or len(own) == len(result.hits):
        return result
    return SearchResult(
        status=result.status,
        hits=own,
        ragger_trace_id=result.ragger_trace_id,
        raw_response=result.raw_response,
    )


def _is_product_doc(hit: Hit, product: Product) -> bool:
    return any(hit.doc_id.startswith(doc_id) for doc_id in product.doc_ids)


# Dowód czynności w treści fragmentu (klucze jak FEE_DETAILS / fee_topic). Ragger rankuje
# duże tabele opłat semantycznie: właściwy wiersz bywa na 4.–10. miejscu, za ogólnikami.
_DETAIL_EVIDENCE = {
    "instant_transfer": re.compile(r"natychmiastow|express elixir"),
    "currency_conversion": re.compile(r"przewalutowan"),
    "outside_eea": re.compile(r"za granic|\beog\b|europejsk"),
    "abroad": re.compile(r"za granic|\beog\b|europejsk"),
    "online": re.compile(r"internetow"),
    "branch": re.compile(r"oddzia|placowk"),
    "atm": re.compile(r"bankomat"),
    "transfer": re.compile(r"przelew"),
}


def prefer_detail_hits(result: SearchResult, keys: tuple[str, ...]) -> SearchResult:
    """Fragmenty z dowodem żądanej czynności idą pierwsze; przy pełnym dowodzie odpadają inne."""
    patterns = [_DETAIL_EVIDENCE[key] for key in dict.fromkeys(keys) if key in _DETAIL_EVIDENCE]
    if not patterns or len(result.hits) < 2:
        return result
    scores = [
        sum(bool(p.search(_norm(f"{hit.title} {hit.text}"))) for p in patterns)
        for hit in result.hits
    ]
    if not any(scores):
        return result
    order = sorted(range(len(scores)), key=lambda i: (-scores[i], i))
    if max(scores) == len(patterns):
        # Są fragmenty z pełnym dowodem czynności: pozostałe to inne opłaty (G1 id 3, 7).
        order = [i for i in order if scores[i] == len(patterns)]
    return dataclasses.replace(result, hits=[result.hits[i] for i in order])
