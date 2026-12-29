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
from bot_core.grounding import numbers_in, ungrounded_numbers
from bot_core.knowledge import Hit, SearchResult
from bot_core.openrouter import OpenRouterClient, OpenRouterError, OpenRouterTimeout
from bot_core.persona.masking import redact_for_search, redact_pii
from bot_core.prompts import ANSWER_TEXT, ANSWER_VOICE, REFORMAT_PROMPT, with_answer_rules
from bot_core.spoken_numbers import spell_numbers

logger = logging.getLogger(__name__)

Channel = Literal["text", "voice"]
_MAX_SENTENCE_CHARS = 2000
PromptLookup = Callable[[Channel], str]


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    # D-154: w czacie element może być blokiem Markdown (tabela GFM, lista); głos dostaje zdania
    # zwykłym tekstem przez `speak_sentence`. Limit mieści tabelę kilku produktów.
    sentences: list[Annotated[str, Field(min_length=1, max_length=_MAX_SENTENCE_CHARS)]] = Field(
        max_length=6
    )
    sources: list[Annotated[int, Field(ge=0)]] = Field(max_length=3)
    # F4: niepewność (kilka wariantów w dokumentach, zbyt ogólne pytanie) → dopytanie.
    needs_clarification: bool = False
    # Jedno zdanie dla operatora, czemu model odmawia/dopytuje; nigdy nie trafia do klienta.
    reason: Annotated[str, Field(max_length=300)] = ""
    # D-147: samodzielne pytanie, które bot właśnie zaproponował klientowi na końcu odpowiedzi
    # („Jak zmienić hasło do serwisu internetowego?”); puste, gdy nic nie proponuje.
    # Po `sentences`, więc nie wstrzymuje streamingu zdań.
    offer: Annotated[str, Field(max_length=300)] = ""
    # D-164: przy odmowie (puste sentences) krótki temat pytania („kantor internetowy”), żeby
    # klient usłyszał, czego dokumenty nie obejmują; puste = standardowa odmowa.
    missing_topic: Annotated[str, Field(max_length=80)] = ""


def answer_schema() -> dict[str, object]:
    schema = Answer.model_json_schema()
    # Strict tool: każde pole obecne na wejściu; domyślne False tylko dla starszych odpowiedzi.
    schema["required"] = list(schema["properties"])
    return schema


class SentenceParser:
    """Przyrostowy parser JSON-a odpowiedzi: oddaje ukończone napisy z tablicy `sentences`.

    Zdanie jest gotowe dopiero po zamykającym cudzysłowie, więc zdanie przecięte na
    granicy kawałka czeka na resztę. Escapy dekoduje `json.loads`.
    Tylko tablica `sentences` na najwyższym poziomie; resztę walidacja robi na końcu.
    """

    def __init__(self) -> None:
        self._depth = 0
        self._in_string = False
        self._escaped = False
        self._buf: list[str] = []
        self._key: str | None = None  # ostatni napis-klucz na poziomie 1
        self._expect_key = False
        self._in_array = False
        self._finished = False

    def feed(self, chunk: str) -> list[str]:
        out: list[str] = []
        for ch in chunk:
            if self._in_string:
                self._buf.append(ch)
                if self._escaped:
                    self._escaped = False
                elif ch == "\\":
                    self._escaped = True
                elif ch == '"':
                    self._in_string = False
                    raw = "".join(self._buf)
                    self._buf = []
                    self._string_done(raw, out)
                continue
            if ch == '"':
                self._in_string = True
                self._buf = [ch]
            elif ch == "{":
                self._depth += 1
                self._expect_key = self._depth == 1
            elif ch == "[":
                self._depth += 1
                if self._depth == 2 and self._key == "sentences" and not self._finished:
                    self._in_array = True
            elif ch == "]":
                if self._in_array and self._depth == 2:
                    self._in_array, self._finished = False, True
                self._depth -= 1
            elif ch == "}":
                self._depth -= 1
            elif ch == "," and self._depth == 1:
                self._expect_key = True
        return out

    def partial(self) -> str:
        """Dotychczasowa treść zdania, którego napis jeszcze się nie zamknął (D-165)."""
        if not (self._in_string and self._in_array and self._depth == 2):
            return ""
        raw = "".join(self._buf)
        while raw:
            try:
                value = json.loads(raw + '"')
            except ValueError:
                raw = raw[: raw.rfind("\\")] if "\\" in raw else ""  # urwany escape
                continue
            # Połówka pary surogatów (`\\ud83d`) czeka na drugą.
            return str(value).rstrip("".join(map(chr, range(0xD800, 0xDC00))))
        return ""

    def _string_done(self, raw: str, out: list[str]) -> None:
        if self._depth == 1 and self._expect_key:
            try:
                self._key = json.loads(raw)
            except ValueError:
                self._key = None
            self._expect_key = False
        elif self._in_array and self._depth == 2:
            try:
                value = json.loads(raw)
            except ValueError:
                return
            if isinstance(value, str):
                out.append(value)


# Zdanie-odmowa nie wychodzi przed końcem odpowiedzi: o odmowie (puste `sources`) model
# mówi dopiero po `sentences`, a rozpoczętego zdania nie da się cofnąć.
_REFUSAL = re.compile(
    r"nie mam (tej )?informacji|nie znalazł|nie posiadam|nie jestem w stanie|brak informacji|"
    r"nie wiem|nie mogę (tego )?potwierdzić",
    re.IGNORECASE,
)
# D-164: spójne z już wypowiedzianymi zdaniami (te zostają): nazywa brak i oferuje konsultanta,
# zamiast przeczyć „Przepraszam, nie mogę tego potwierdzić” po podanych faktach.
_RETRACTION = (
    "Pełnego wyliczenia nie potwierdzam w dokumentach, mogę przekazać sprawę konsultantowi."
)
_MAX_SENTENCES = 6


# D-151: znacznik anonimizacji z dokumentów ([telefon], [email], [pesel], [ukryte]) nigdy nie
# trafia do klienta; link markdown „[tytuł](url)” to nie znacznik.
_PLACEHOLDER = re.compile(
    r"\[(telefon|email|e-mail|pesel|ukryte|[a-ząćęłńóśźż _-]{2,20})\](?!\()", re.I
)
_MASKED_REPLY = {
    "telefon": "Nie mam tego numeru telefonu w swoich materiałach, "
    "sprawdź go na stronie banku lub w aplikacji.",
    "email": "Nie mam tego adresu e-mail w swoich materiałach, "
    "sprawdź go na stronie banku lub w aplikacji.",
}
_MASKED_DEFAULT = (
    "Nie mam tej informacji w swoich materiałach, sprawdź ją na stronie banku lub w aplikacji."
)


def _mask_safe(sentences: list[str]) -> tuple[list[str], bool]:
    """Zdanie ze znacznikiem anonimizacji → bezpieczne zdanie (bez powtórzeń)."""
    out: list[str] = []
    hit = False
    for sentence in sentences:
        match = _PLACEHOLDER.search(sentence)
        if match is None:
            out.append(sentence)
            continue
        hit = True
        kind = match.group(1).casefold().replace("e-mail", "email")
        safe = _MASKED_REPLY.get(kind, _MASKED_DEFAULT)
        if safe not in out:
            out.append(safe)
    return out, hit


def _client_text(query: str, history: str) -> str:
    """Pytanie i wcześniejsze wypowiedzi klienta (bez bota): krotności (D-163)."""
    said = [query]
    for line in history.splitlines():
        try:
            said.append(str(json.loads(line).get("klient", "")))
        except (ValueError, AttributeError):
            continue
    return "\n".join(said)


# Model potrafi oddać polską literę jako URL-encoding w środku zdania („szczeg%C3%B3ły”).
# Tylko sekwencje UTF-8 spoza ASCII: „%20” i inne znaki z procentem zostają.
_PERCENT_UTF8 = re.compile(r"(?:%[C-F][0-9A-F](?:%[89AB][0-9A-F]){1,3})", re.IGNORECASE)


def _decode_match(match: re.Match[str]) -> str:
    try:
        decoded = bytes.fromhex(match.group().replace("%", "")).decode()
    except UnicodeDecodeError:
        return match.group()
    # Znaków sterujących (np. odwracających kierunek tekstu) nie odtwarzamy.
    return decoded if decoded.isprintable() else match.group()


def _decode_percent(text: str) -> str:
    """%XX → litera, poza linkami i ścieżkami (tam kodowanie jest poprawne)."""
    return re.sub(
        r"\S+",
        lambda word: (
            word.group()
            if "/" in word.group() or "www." in word.group()
            else _PERCENT_UTF8.sub(_decode_match, word.group())
        ),
        text,
    )


_COMPLETE_WORDS = re.compile(r"(?s).*\s")
_DIGIT_TAIL = re.compile(r"(?:\S*\d\S*(?:\s+|$))+$")


def _draft_prefix(partial: str) -> str:
    """Część niedokończonego zdania, którą można pokazać (D-165).

    Urwane słowo czeka na resztę, a końcówka z cyframi na następne słowo: numer konta, PESEL
    czy kwota w grupach muszą być całe, zanim ocenią je redakcja i strażnik liczb.
    """
    match = _COMPLETE_WORDS.match(partial.lstrip())
    return _DIGIT_TAIL.sub("", match.group()).rstrip() if match else ""


class _SentenceStreamer:
    """Wypuszcza ukończone zdania zaraz po napłynięciu, o ile przejdą lokalne strażniki.

    Zdanie z liczbą spoza dokumentów, zdanie-odmowa albo każde zdanie po wstrzymanym zostają
    do końca odpowiedzi (kolejność zachowana: wychodzi tylko prefiks). Ostateczną walidację
    (źródła, schemat, dopytanie) robi `answer()` po całości.

    `draft` (D-165, tylko czat) dostaje przyrosty niedokończonego zdania; `None` = wycofaj je.
    Gotowe zdanie zastępuje przyrosty po stronie odbiorcy.
    """

    def __init__(
        self,
        emit: Callable[[str], None],
        passed: list[Hit],
        marks: dict[str, int],
        draft: Callable[[str | None], None] | None = None,
    ) -> None:
        self._emit = emit
        self._draft = draft
        self._shown = ""  # przyrosty bieżącego zdania już wysłane
        self._docs = [f"{h.title}\n{h.text}" for h in passed]
        self._urls = [h.url for h in passed if h.url]
        self._marks = marks
        self._parser = SentenceParser()
        self._held = False
        self._count = 0
        self._said: set[str] = set()

    def feed(self, chunk: str, elapsed_ms: int) -> None:
        try:
            for raw in self._parser.feed(chunk):
                self._offer(raw, elapsed_ms)
            if self._draft is not None:
                self._extend(self._parser.partial(), elapsed_ms)
        except Exception:  # noqa: BLE001 - streaming nie może psuć odpowiedzi składanej na końcu
            self._hold()
            logger.warning("sentence streaming stopped", extra={"stage": "answer_stream"})

    def _hold(self) -> None:
        self._held = True
        if self._shown and self._draft is not None:
            self._shown = ""
            self._draft(None)

    def _extend(self, partial: str, elapsed_ms: int) -> None:
        if self._held or self._count >= _MAX_SENTENCES or len(partial) > _MAX_SENTENCE_CHARS:
            return
        prefix = _draft_prefix(_decode_percent(partial))
        if self._draft is None:
            return
        if len(prefix) <= len(self._shown) or not prefix.startswith(self._shown):
            return
        if self._count == 0 and _REFUSAL.search(prefix):
            self._hold()
            return
        # Dane do zamaskowania albo liczba (jeszcze) bez pokrycia: przyrosty stają, a o losie
        # zdania decyduje `_offer`, gdy będzie całe.
        if (
            redact_pii(prefix, keep_urls=True, keep_contacts=True) != prefix
            or _PLACEHOLDER.search(prefix)
            or (numbers_in(prefix) and ungrounded_numbers([prefix], self._docs, self._urls))
        ):
            return
        self._marks.setdefault("first_delta_ms", elapsed_ms)
        self._draft(prefix[len(self._shown) :])
        self._shown = prefix

    def _offer(self, raw: str, elapsed_ms: int) -> None:
        if self._held or self._count >= _MAX_SENTENCES:
            return
        sentence = redact_pii(_decode_percent(raw.strip()), keep_urls=True, keep_contacts=True)
        if (
            not sentence
            or len(raw) > _MAX_SENTENCE_CHARS
            or (self._count == 0 and _REFUSAL.search(sentence))
            or ungrounded_numbers([sentence], self._docs, self._urls)
        ):
            self._hold()
            return
        if _PLACEHOLDER.search(sentence):
            sentence = _mask_safe([sentence])[0][0]
            if sentence in self._said:  # końcowa odpowiedź nie powtarza bezpiecznego zdania
                self._hold()
                return
        self._shown = ""
        self._said.add(sentence)
        self._count += 1
        self._marks.setdefault("first_sentence_ms", elapsed_ms)
        self._emit(sentence)


def _safe_topic(raw: str) -> str:
    """D-164: temat braku z modelu to jedna krótka fraza bez znaczników, linków i cyfr."""
    topic = redact_pii(raw.strip(), keep_urls=False, keep_contacts=False)
    if not topic or _PLACEHOLDER.search(topic) or re.search(r"[\d\[\]<>|*#]|https?:", topic):
        return ""
    return topic.rstrip(".")


def _retract(reply: responder.Reply, emitted: list[str]) -> responder.Reply:
    """Odpowiedź odrzucona po wypuszczeniu zdań: klient je usłyszał, więc zostają w tekście
    tury, a po nich pada jedno zdanie sprostowania zamiast standardowej odmowy."""
    if not emitted:
        return reply
    trace = reply.answer_trace or {}
    if (
        trace.get("abstain_reason") in (None, "clarify")
        and reply.sentences[: len(emitted)] == emitted
    ):
        return reply  # zaakceptowana; wypuszczone zdania to jej prefiks
    trace = {**trace, "streamed_before_reject": len(emitted)}
    return dataclasses.replace(
        reply, sentences=[*emitted, _RETRACTION], citations=[], answer_trace=trace
    )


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
            "offer": answer.offer,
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
        voice_model: str | None = None,
        max_docs: int = DEFAULT_MAX_DOCS,
        max_context_chars: int = DEFAULT_MAX_CONTEXT_CHARS,
    ) -> None:
        self.client = client
        self.max_docs = max_docs
        self.max_context_chars = max_context_chars
        self._prompt_lookup = prompt_lookup
        self._text_prompt = text_prompt
        self._voice_prompt = voice_prompt
        self.voice_model = voice_model or None

    def model_for(self, channel: Channel) -> str | None:
        """D-150: głos ma własny model odpowiedzi; None = domyślny klienta (czat)."""
        return self.voice_model if channel == "voice" else None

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
        on_sentence: Callable[[str], None] | None = None,
        on_draft: Callable[[str | None], None] | None = None,
    ) -> responder.Reply:
        """Odpowiedź z dokumentów; `on_sentence` dostaje ukończone zdania jeszcze w trakcie
        generowania (czat i TTS), a ostateczny `Reply` zawsze zaczyna się od nich.
        `on_draft` (D-165) dostaje przyrosty zdania w budowie; `None` = wycofaj je."""
        emitted: list[str] = []

        def emit(sentence: str) -> None:
            emitted.append(sentence)
            if on_sentence is not None:
                on_sentence(sentence)

        reply = self._answer(
            result,
            query,
            channel,
            tool_results,
            system_prompt,
            history,
            emit if on_sentence is not None else None,
            on_draft,
        )
        return _retract(reply, emitted)

    def reformat(self, previous: str, request: str) -> responder.Reply:
        """D-154: ta sama odpowiedź w innej formie (tabela, lista, krócej) — bez wyszukiwania.

        Jedynym „dokumentem” jest poprzednia odpowiedź bota, więc strażnik `ungrounded_number`
        pilnuje, by przeformatowanie nie dodało liczby, której w niej nie było.
        """
        hit = Hit(
            doc_id="previous-answer",
            title="Poprzednia odpowiedź",
            text=previous,
            locator="",
            score=1.0,
        )
        return self.answer(
            SearchResult("ok", [hit]),
            request,
            channel="text",
            system_prompt=REFORMAT_PROMPT,
        )

    def _answer(
        self,
        result: SearchResult,
        query: str,
        channel: Channel,
        tool_results: tuple[PromptSafeResult, ...],
        system_prompt: str | None,
        history: str,
        emit: Callable[[str], None] | None,
        draft: Callable[[str | None], None] | None,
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
        # D-144: kolejność kluczy to kolejność tekstu dla modelu — zmienne na końcu, pytanie
        # ostatnie. Dokumenty w kolejności trafności z wyszukiwarki.
        payload = {
            "documents": [
                {
                    "source": i,
                    "text": redact_for_search(hit.text, keep_urls=True, keep_contacts=True),
                    # Głos: model kopiuje `title` dosłownie, więc dostaje od razu krótką nazwę.
                    "title": redact_for_search(
                        spoken_source_name(hit.title) if channel == "voice" else hit.title,
                        keep_contacts=True,
                    ),
                    "locator": redact_for_search(hit.locator, keep_contacts=True),
                    # D-167: nagłówek sekcji niesie okres tabeli („Tabela archiwalna – do …”).
                    **(
                        {"section": redact_for_search(hit.section, keep_contacts=True)}
                        if hit.section
                        else {}
                    ),
                    **({"source_url": hit.url} if hit.url else {}),
                }
                for i, hit in enumerate(passed)
            ],
            # D-115: poprzednie wymiany rozmowy (niezaufane dane) — pytania dopowiadające.
            "conversation": redact_for_search(history),
            "tool_results": [redact_for_search(item.for_prompt) for item in tool_results],
            "question": redact_for_search(query),
        }
        answer: Answer | None = None
        marks: dict[str, int] = {}
        streamer = _SentenceStreamer(emit, passed, marks, draft) if emit is not None else None
        try:
            completion = self.client.complete(
                json.dumps(payload, ensure_ascii=False),
                answer_schema(),
                with_answer_rules(
                    system_prompt if system_prompt is not None else self.prompt_for(channel),
                    channel,
                ),
                tool_name="answer_knowledge",
                model=self.model_for(channel),
                # Pola są już zredagowane osobno; drugi przebieg nie może psuć `source_url`.
                keep_urls=True,
                keep_contacts=True,  # D-152: drugi przebieg nie maskuje kontaktów z dokumentów
                max_tokens=ANSWER_MAX_TOKENS,
                response_format=True,
                on_content=streamer.feed if streamer is not None else None,
                marks=marks,
                # D-149: instrukcje są stałe; wszystko zmienne jest w wiadomości użytkownika.
                cache_system=True,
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
            # D-148: klient dostaje tekst bez kodu; status i kategoria tylko w śladzie Debug.
            return dataclasses.replace(
                responder.technical_problem(reason="provider_error"),
                answer_trace=_trace(passed, abstain_reason=code, detail=exc.detail),
            )
        if not any(s.strip() for s in answer.sentences) and not answer.sources:
            # Model uznał, że dokumenty nie odpowiadają na pytanie (puste sentences/sources).
            return dataclasses.replace(
                responder.no_information(_safe_topic(_decode_percent(answer.missing_topic))),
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
        sentences = [
            redact_pii(_decode_percent(s.strip()), keep_urls=True, keep_contacts=True)
            for s in answer.sentences
            if s.strip()
        ]
        if not sentences:
            return dataclasses.replace(
                responder.from_knowledge(SearchResult("no_evidence")),
                answer_trace=_trace(passed, abstain_reason="model_declined", answer=answer),
            )
        if any(_decode_percent(s) != s for s in answer.sentences):
            logger.warning("answer percent-encoding repaired", extra={"stage": "answer"})
        sentences, masked = _mask_safe(sentences)
        if answer.needs_clarification:
            return _clarification(sentences, answer, passed)
        if ungrounded_numbers(
            sentences,
            # Strażnik liczy na wszystkich przekazanych dokumentach (nie tylko cytowanych).
            (f"{h.title}\n{h.text}" for h in passed),
            (h.url for h in passed if h.url),
            counts_from=_client_text(query, history),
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
        for i in dict.fromkeys(answer.sources):
            hit = passed[i]
            location = (hit.doc_id, hit.locator)
            if location in seen_locations:
                continue
            seen_locations.add(location)
            citations.append(hit)
        offer = redact_pii(
            _decode_percent(answer.offer.strip()), keep_urls=True, keep_contacts=True
        )
        if _PLACEHOLDER.search(offer):
            offer, masked = "", True
        return responder.Reply(
            sentences=sentences,
            citations=citations,
            knowledge_answer={
                "sentences": list(answer.sentences),
                "sources": list(dict.fromkeys(answer.sources)),
                "offer": offer,
            },
            answer_trace=_trace(
                passed,
                abstain_reason=None,
                detail="masked_placeholder" if masked else None,
                answer=answer,
                rejected=list(answer.sentences) if masked else None,
            ),
        )


_MARKDOWN_LINK = re.compile(r"\[([^\]\n]+)\]\(https?://[^\s)]+\)")
_SPOKEN_URL = re.compile(r"\s*\(?https?://[^\s)]*[^\s).,;:!?]\)?")
_MAX_SPOKEN_WORDS = 6
_DANGLING = {"i", "oraz", "w", "z", "ze", "dla", "do", "od", "o", "na", "po", "przez", "–", "-"}


_TABLE_ROW = re.compile(r"^\s*\|.*\|\s*$")
_TABLE_SEPARATOR = re.compile(r"^[\s|:-]+$")
_LIST_MARK = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+")
_HEADING_OR_QUOTE = re.compile(r"^\s*(?:#{1,6}|>)\s*")
_MARKUP_CHARS = ("\n", "|", "*", "#", "`", ">")


def plain_markdown(text: str) -> str:
    """D-154/D-161: Markdown → zwykły tekst do mowy: tabela → zdania per wiersz
    („Produkt: kolumna wartość, …”), lista → osobne zdania, bez nagłówków `#`, cytatów `>`,
    kodu `` ` `` i `**`/`*`."""
    if not any(mark in text for mark in _MARKUP_CHARS):
        return text
    header: list[str] = []
    out: list[str] = []
    for line in text.splitlines():
        if _TABLE_ROW.match(line):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if _TABLE_SEPARATOR.match(line.strip("|")) and not any(c.strip("-: ") for c in cells):
                continue
            if not header:
                header = cells
                continue
            rest = [
                f"{header[i]} {c}" if i < len(header) and header[i] else c
                for i, c in enumerate(cells[1:], 1)
                if c
            ]
            out.append(f"{cells[0]}: {', '.join(rest)}" if rest else cells[0])
            continue
        header = []
        line = _LIST_MARK.sub("", _HEADING_OR_QUOTE.sub("", line)).strip()
        if line:
            out.append(line)
    plain = " ".join(o if o.endswith((".", "!", "?", ":")) else f"{o}." for o in out)
    return plain.replace("**", "").replace("__", "").replace("*", "").replace("`", "")


def speak_sentence(sentence: str, titles: list[str]) -> str:
    """Jedno zdanie do przeczytania na głos: bez linków, markdown i pełnych tytułów."""
    sentence = plain_markdown(sentence)
    spoken = _SPOKEN_URL.sub("", _MARKDOWN_LINK.sub(r"\1", sentence))
    for title in sorted(set(titles), key=len, reverse=True):
        if title.strip():
            spoken = spoken.replace(title.strip(), spoken_source_name(title))
    return spell_numbers(spoken)  # D-151: cyfry od modelu → słowa dopiero po strażniku


def speakable(reply: responder.Reply, titles: list[str]) -> responder.Reply:
    """Odpowiedź do przeczytania na głos; cytaty zostają w `citations` (czat i Debug)."""
    return dataclasses.replace(
        reply, sentences=[speak_sentence(sentence, titles) for sentence in reply.sentences]
    )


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
