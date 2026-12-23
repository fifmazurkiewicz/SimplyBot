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

from bot_core.knowledge import Hit, SearchResult

# Aliasy zbyt ogólne, żeby ustawiać produkt sesji (np. „auto”, „logowanie”).
_GENERIC_ALIASES = frozenset({"auto", "waluta", "logowanie", "aplikacja mobilna"})
_WORD = re.compile(r"\w+")
GENERIC_DEBIT_CARD = "karty_debetowe_toip"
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
    markers: tuple[str, ...]  # frazy widoczne w odpowiedzi /v1/search (tytuł, treść, źródło)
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
            tuple(p["markers"]),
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


@dataclass(frozen=True)
class Mentions:
    """D-106: co klient jawnie wymienił. Ogólna „karta debetowa” to kategoria, nie produkt."""

    products: tuple[Product, ...]
    generic_card: bool
    rest: str  # wypowiedź bez rozpoznanych aliasów (do oceny „czystej deklaracji”)
    norm: str

    @property
    def ambiguous(self) -> bool:
        return len(self.products) + int(self.generic_card) > 1

    @property
    def category_only(self) -> bool:
        return self.generic_card and not self.products


def mentions(text: str) -> Mentions:
    norm = f" {_norm(text)} "
    found: dict[str, Product] = {}
    rest = norm
    for alias, product_id in _ALIASES:  # najdłuższe aliasy pierwsze
        needle = f" {alias} "
        if needle in rest:
            found[product_id] = PRODUCTS[product_id]
            rest = rest.replace(needle, " ")
    generic = found.pop(GENERIC_DEBIT_CARD, None) is not None
    return Mentions(tuple(found.values()), generic, rest, norm)


def detect(text: str) -> Mention | None:
    """Jeden jawnie wymieniony produkt. Dwa produkty, kategoria „karta debetowa” obok produktu
    albo sygnał („euro”) nie ustawiają produktu — bot dopytuje (D-106)."""
    m = mentions(text)
    if len(m.products) != 1 or m.generic_card:
        return None
    declared = any(f" {cue} " in m.norm for cue in _CUES)
    rest = m.rest
    for cue in _CUES:
        rest = rest.replace(f" {cue} ", " ")
    residual = [w for w in rest.split() if w not in _FILLER]
    return Mention(m.products[0], pure_declaration=declared and not residual)


_VOICE_CATALOG_ITEMS = 3
_CATALOG_KINDS = {
    "account": frozenset({"ROR", "oszczędnościowy"}),
    "card": frozenset({"karta"}),
    "loan": frozenset({"kredyt"}),
}
CATALOG_LABELS = {"account": "konta", "card": "karty", "loan": "kredyty i pożyczki"}
_NOT_LISTED = frozenset({GENERIC_DEBIT_CARD, "lokaty"})


def catalog_kinds(text: str) -> tuple[str, ...]:
    """Kategorie listy z wypowiedzi (konta / karty / kredyty); bez wskazania — wszystkie."""
    norm = _norm(text)
    kinds = tuple(
        kind
        for kind, pattern in (
            ("account", r"\bkont|\brachun"),
            ("card", r"\bkart"),
            ("loan", r"\bkredyt|\bpozyczk|\bhipotek"),
        )
        if re.search(pattern, norm)
    )
    return kinds or ("account", "card", "loan")


_CATALOG_QUESTION = re.compile(
    r"^(?:a )?(?:jakie|jakich|co) (?:sa |macie |mozna |oferujecie |jest )?"
    r"(?:dostepn\w*|macie|oferujecie|w ofercie)(?: \w+)?(?: produkty| konta| karty)?$"
    r"|^(?:a )?jakie (?:macie |oferujecie )?(?:produkty|konta|karty)$"
)


def is_catalog_question(text: str) -> bool:
    """Lokalna siatka dla krótkiego „jakie są dostępne (produkty)?”, gdy klasyfikator da unclear
    (ASR w głosie gubi kontekst); całość wypowiedzi musi być takim pytaniem."""
    return bool(_CATALOG_QUESTION.match(_norm(text)))


_KNOWLEDGE_ASK = re.compile(
    r"\b(?:wiesz cos o|opowiedz\w* (?:mi )?o|powiedz\w* (?:mi )?(?:cos )?o"
    r"|co (?:wiesz|mozesz powiedziec) o|co to (?:jest|sa)|jak dziala"
    r"|jakie (?:sa |macie |oferujecie )?(?:kredyty|pozyczki))\b"
)


def is_knowledge_ask(text: str) -> bool:
    """„wiesz coś o pożyczkach?”, „opowiedz o kredycie”, „jakie macie pożyczki?” to pytanie o
    wiedzę (Ragger), nie prośba o listę produktów do wyboru — także dla kont i kart."""
    norm = _norm(text)
    if _KNOWLEDGE_ASK.search(norm):
        return True
    return catalog_kinds(text) == ("loan",)


_HOWTO = re.compile(
    r"^(?:(?:a|no|to|dobrze|prosze|hej|czesc)\s+)*"
    r"(?:jak|w jaki sposob|jakim sposobem|co (?:mam |trzeba |nalezy )?zrobic"
    r"|gdzie (?:moge|mam|jest|znajde)|czy (?:moge|mozna)|jakie kroki)\b"
)


def is_howto_question(text: str) -> bool:
    """„Jak odblokować konto?”, „w jaki sposób mogę to wyklikać?”: pytanie o sposób (wiedza,
    Ragger), a nie prośba o wykonanie czynności. Imperatyw („odblokuj konto”) tu nie pasuje."""
    return _HOWTO.search(_norm(text)) is not None


def catalog_groups(kinds: tuple[str, ...]) -> list[tuple[str, list[str]]]:
    """Nazwy handlowe z products.json (D-111) pogrupowane: (etykieta, nazwy), kolejność katalogu."""
    groups = (
        (
            CATALOG_LABELS[kind],
            [
                p.name
                for p in PRODUCTS.values()
                if p.type in _CATALOG_KINDS[kind] and p.product_id not in _NOT_LISTED
            ],
        )
        for kind in kinds
    )
    return [(label, names) for label, names in groups if names]


def catalog_names(kinds: tuple[str, ...]) -> list[str]:
    return [name for _, names in catalog_groups(kinds) for name in names]


def acknowledge(product: Product) -> list[str]:
    return [f"Rozumiem, chodzi o {product.name}.", "W czym mogę pomóc?"]


def names_product(text: str, product: Product) -> bool:
    """Czy tekst już wskazuje produkt (nazwa handlowa albo alias, także odmieniony:
    „w Koncie za Zero”) — wtedy nie doklejamy nazwy, bo zdublowana psuje wyszukiwanie."""
    return product.name.lower() in text.lower() or any(
        p.product_id == product.product_id for p in mentions(text).products
    )


def augment_query(query: str, product: Product | None) -> str:
    # Klasyfikator mógł już dołączyć nazwę produktu z bieżącej wypowiedzi.
    if product is None:
        return query
    if product.name in query:
        return f"TOiP tabela {product.toip_table} {query}" if product.toip_table else query
    return f"{product.query_hint} {query}"


_FEE_VALUE = re.compile(r"\d+(?:[.,]\d+)?\s*(?:zl|pln|%)|bezplat|bez oplat")
# „…kartą lub BLIKIEM (z wyłączeniem przelewów)” to opłata za kartę, nie za przelew.
_EXCLUDES_TRANSFERS = "z wylaczeniem przelewow"
_EVIDENCE_ROW = re.compile(r"(?:\r?\n)+|(?<=[.!?])\s+")


def _has_fee_evidence(hit: Hit, keys: tuple[str, ...]) -> bool:
    """Dowód opłaty = czynność i wartość w tym samym wierszu/zdaniu TOiP."""
    patterns = [DETAIL_EVIDENCE[key] for key in dict.fromkeys(keys) if key in DETAIL_EVIDENCE]
    rows = (_norm(row).replace(_EXCLUDES_TRANSFERS, "") for row in _EVIDENCE_ROW.split(hit.text))
    return bool(patterns) and any(
        all(pattern.search(row) for pattern in patterns) and _FEE_VALUE.search(row) for row in rows
    )


def prefer_product_hits(
    result: SearchResult, product: Product | None, evidence_keys: tuple[str, ...] = ()
) -> SearchResult:
    """Zawęża do produktu tylko z dowodem czynności i stawki.

    Produktowy odnośnik typu „zgodnie z Częścią VII” nie może ukryć ogólnego TOiP,
    który zawiera faktyczną stawkę.
    """
    if product is None or not product.markers or not result.hits:
        return result
    own = [h for h in result.hits if is_product_doc(h, product)]
    if not own:
        return result
    recognized_keys = tuple(key for key in evidence_keys if key in DETAIL_EVIDENCE)
    if len(own) == len(result.hits):
        if not recognized_keys:
            return result
        # Wszystko z dokumentów produktu: fragment z dowodem opłaty idzie przed resztę.
        ranked = sorted(own, key=lambda hit: not _has_fee_evidence(hit, recognized_keys))
        return dataclasses.replace(result, hits=ranked)
    if not recognized_keys:
        return dataclasses.replace(result, hits=own)
    own_with_evidence = [hit for hit in own if _has_fee_evidence(hit, recognized_keys)]
    if own_with_evidence:
        return dataclasses.replace(result, hits=own_with_evidence)
    general_with_evidence = [
        hit
        for hit in result.hits
        if not is_product_doc(hit, product) and _has_fee_evidence(hit, recognized_keys)
    ]
    return dataclasses.replace(result, hits=general_with_evidence or result.hits)


def fee_evidence_is_general_only(hits: list[Hit], keys: tuple[str, ...]) -> bool:
    """Dowód opłaty pochodzi tylko z dokumentów ogólnych (żaden nie jest dokumentem produktu).

    Wtedy brak produktu w sesji nie zmienia stawki: odpowiadamy z taryfy ogólnej, zamiast
    dopytywać o produkt (D-106 dopytuje, gdy produkty różnią się stawką).
    """
    recognized = tuple(key for key in keys if key in DETAIL_EVIDENCE)
    if not recognized:
        return False
    evidence = [hit for hit in hits if _has_fee_evidence(hit, recognized)]
    return bool(evidence) and not any(
        is_product_doc(hit, product)
        for hit in evidence
        for product in PRODUCTS.values()
        if product.markers
    )


def uses_general_tariff(result: SearchResult, product: Product | None) -> bool:
    return bool(
        product is not None
        and result.hits
        and not any(is_product_doc(hit, product) for hit in result.hits)
    )


def is_product_doc(hit: Hit, product: Product) -> bool:
    """ADR 0002: produkt rozpoznajemy po polach kontraktu /v1/search (tytuł, treść, etykieta
    źródła), nigdy po `doc_id`, nazwie pliku ani innym identyfikatorze indeksu Raggera."""
    haystack = f" {_norm(f'{hit.title} {hit.locator} {hit.text}')} "
    return any(f" {_norm(marker)} " in haystack for marker in product.markers)


# Dowód czynności w treści fragmentu (klucze jak FEE_DETAILS / fee_topic). Ragger rankuje
# duże tabele opłat semantycznie: właściwy wiersz bywa na 4.–10. miejscu, za ogólnikami.
DETAIL_EVIDENCE = {
    "instant_transfer": re.compile(r"natychmiastow|express elixir"),
    "currency_conversion": re.compile(r"przewalutowan"),
    "outside_eea": re.compile(r"za granic|\beog\b|europejsk"),
    "abroad": re.compile(r"za granic|zagranicz|\beog\b|europejsk"),
    "online": re.compile(r"internetow"),
    "branch": re.compile(r"oddzia|placowk"),
    "blik": re.compile(r"\bblik"),
    "atm": re.compile(r"bankomat"),
    "transfer": re.compile(r"przelew"),
    "account": re.compile(r"prowadzeni|utrzymani|rachun|konto"),
    "card_replacement": re.compile(r"wymian|wydani|wznowieni|duplikat"),
}


def has_product_fee_evidence(result: SearchResult, product: Product, keys: tuple[str, ...]) -> bool:
    return any(is_product_doc(h, product) and _has_fee_evidence(h, keys) for h in result.hits)


def prefer_detail_hits(result: SearchResult, keys: tuple[str, ...]) -> SearchResult:
    """Fragmenty z dowodem żądanej czynności idą pierwsze; przy pełnym dowodzie odpadają inne."""
    patterns = [DETAIL_EVIDENCE[key] for key in dict.fromkeys(keys) if key in DETAIL_EVIDENCE]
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


_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
_ROW_INDEX = re.compile(r"^\W*\d+[.)]\s*\|?")


def fees_identical(hits: list[Hit], keys: tuple[str, ...]) -> bool:
    """D-106: wyjątek od dopytania — wiersz żądanej opłaty ma te same liczby w każdym fragmencie.

    Nie da się tego stwierdzić bez dowodu czynności (brak wzorców, brak liczb) → False.
    """
    patterns = [DETAIL_EVIDENCE[k] for k in dict.fromkeys(keys) if k in DETAIL_EVIDENCE]
    if not patterns:
        return False
    per_doc: dict[str, frozenset[str]] = {}
    for hit in hits:
        if not all(p.search(_norm(f"{hit.title} {hit.text}")) for p in patterns):
            continue
        lines = hit.text.splitlines()
        rows = [ln for ln in lines if all(p.search(_norm(ln)) for p in patterns)] or [
            ln for ln in lines if any(p.search(_norm(ln)) for p in patterns)
        ]
        found = frozenset(
            n.replace(",", ".") for ln in rows for n in _NUMBER.findall(_ROW_INDEX.sub("", ln))
        )
        if not found:
            continue  # fragment bez kwoty (np. przewodnik) nie zaprzecza stawce z taryf
        # Kilka fragmentów jednego dokumentu: bierzemy najwęższy wiersz (reszta to tabela zbiorcza).
        known = per_doc.get(hit.doc_id)
        if known is None or len(found) < len(known):
            per_doc[hit.doc_id] = found
    return bool(per_doc) and len(set(per_doc.values())) == 1
