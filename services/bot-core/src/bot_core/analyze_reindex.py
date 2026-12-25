"""D-148: port sesji „Analizuj i reindeksuj” i atrapa bez LLM; HTTP izoluje ``ragger_client``.

Kontrakt: Ragger ``docs/api/analyze-reindex.openapi.yaml``. bot-core przekazuje odpowiedzi
bez przekształceń, więc atrapa zwraca te same kształty (tylko dla CI i ``knowledge_client=fake``).
"""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator, Mapping
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol
from urllib.parse import quote

from bot_core.group_documents import GroupDocumentsError

ACTIVE_STATES = frozenset(
    {"analyzing", "awaiting_answers", "planning", "awaiting_plan_approval", "running", "review"}
)
TERMINAL_STATES = frozenset({"published", "rolled_back", "failed", "cancelled"})


def scope_path(group_id: str, doc_id: str | None) -> str:
    if doc_id is None:
        return f"/v1/groups/{quote(group_id, safe='')}/analyze-reindex"
    return f"/v1/documents/{quote(doc_id, safe='')}/analyze-reindex"


class AnalyzeReindexClient(Protocol):
    async def request(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, str],
        body: dict[str, Any] | None,
    ) -> tuple[int, Any]: ...

    async def stream(
        self, path: str, *, params: Mapping[str, str], last_event_id: str | None
    ) -> AsyncIterator[bytes]:
        """Otwiera strumień SSE; błąd otwarcia → :class:`GroupDocumentsError`."""
        ...


def _now() -> str:
    return datetime.now(UTC).isoformat()


class _Refused(Exception):
    def __init__(self, status: int, code: str) -> None:
        super().__init__(code)
        self.status = status
        self.code = code


@dataclass
class _Session:
    view: dict[str, Any]
    messages: list[dict[str, Any]] = field(default_factory=list)
    items: dict[str, dict[str, Any]] = field(default_factory=dict)
    history: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    changes: list[dict[str, Any]] = field(default_factory=list)
    steps: list[tuple[str, Any]] = field(default_factory=list)  # praca „asystenta” do wykonania


def _item(
    item_id: str, title: str, original: str | None, text: str, *, flagged: bool
) -> dict[str, Any]:
    checks = [{"check": "number_in_source", "result": "fail" if flagged else "pass"}]
    if flagged:
        checks[0] |= {"flag": "number_not_in_source", "value": "7 zł"}
    return {
        "item_id": item_id,
        "kind": "chunk",
        "title": title,
        "text": text,
        "original_text": None,
        "product": "Konto Testowe",
        "doc_type": "cennik",
        "source": {
            "doc_id": "doc-wzorcowy",
            "doc_title": "Cennik wzorcowy",
            "page": 2,
            "original_text": original,
            "original_chunk_ids": [f"chunk-{item_id}"] if original else [],
        },
        "verification": {"status": "flagged" if flagged else "verified", "checks": checks},
        "status": "pending",
        "revision": 1,
        "edited": False,
    }


@dataclass
class FakeAnalyzeReindex:
    """Atrapa: stałe pytania, plan i cztery pozycje; każdy odczyt przesuwa pracę o jeden krok."""

    tick_s: float = 0.3
    sessions: dict[str, _Session] = field(default_factory=dict)

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, str],
        body: dict[str, Any] | None,
    ) -> tuple[int, Any]:
        try:
            status, payload = self._handle(method, path, params, body or {})
        except _Refused as exc:
            raise GroupDocumentsError(exc.code, status_code=exc.status) from exc  # type: ignore[arg-type]
        return status, deepcopy(payload)

    async def stream(
        self, path: str, *, params: Mapping[str, str], last_event_id: str | None
    ) -> AsyncIterator[bytes]:
        session = self._find(path.removesuffix("/events"))
        if session is None:
            raise GroupDocumentsError("session_not_found", status_code=404)
        cursor = int(params.get("after_seq") or last_event_id or 0)
        return self._events(session, cursor)

    async def _events(self, session: _Session, cursor: int) -> AsyncIterator[bytes]:
        def frame(name: str, data: object, seq: int | None = None) -> bytes:
            ident = f"id: {seq}\n" if seq is not None else ""
            return f"{ident}event: {name}\ndata: {json.dumps(data)}\n\n".encode()

        sent = len(session.messages) if cursor else 0  # jak w Raggerze
        while True:
            self._advance(session)
            yield frame("state", session.view)
            for message in session.messages[sent:]:
                yield frame("message", message)
            sent = len(session.messages)
            for change in session.changes:
                if change["seq"] > cursor:
                    cursor = change["seq"]
                    yield frame("change", change, cursor)
            if session.view["state"] in TERMINAL_STATES:
                return
            await asyncio.sleep(self.tick_s)

    def _find(self, path: str) -> _Session | None:
        base, _, sid = path.partition("/sessions/")
        session = self.sessions.get(sid)
        if session is None or base != self._base(session):
            return None
        return session

    @staticmethod
    def _base(session: _Session) -> str:
        return scope_path(session.view["group_id"], session.view["doc_id"])

    def _handle(
        self, method: str, path: str, params: Mapping[str, str], body: dict[str, Any]
    ) -> tuple[int, Any]:
        base, _, rest = path.partition("/sessions")
        rest = rest.strip("/")
        if not rest:
            if method == "POST":
                return 202, self._create(base, body)
            rows = [s.view for s in self.sessions.values() if self._base(s) == base]
            return 200, {"items": rows[::-1], "next_cursor": None}
        sid, _, action = rest.partition("/")
        session = self._find(f"{base}/sessions/{sid}")
        if session is None:
            raise _Refused(404, "session_not_found")
        state = session.view["state"]
        if not action:
            if method == "DELETE":
                if state == "published":
                    raise _Refused(409, "session_published")
                session.steps.clear()  # anulowana praca nie może „ożyć” w strumieniu
                self._set(session, "cancelled")
                return 200, session.view
            self._advance(session)
            return 200, session.view
        if action == "messages":
            if method == "GET":
                return 200, {"items": session.messages}
            return 202, self._post_message(session, body)
        if action == "plan":
            if session.view["plan"] is None:
                raise _Refused(404, "plan_not_ready")
            return 200, session.view["plan"]
        if action == "plan/approve":
            return 202, self._approve(session, body)
        if action == "items":
            return 200, {
                "items": list(session.items.values()),
                "next_cursor": None,
                "counts": self._counts(session),
                "last_seq": len(session.changes),
            }
        if action == "items/bulk":
            if method != "POST":
                raise _Refused(404, "not_found")
            if state != "review":
                raise _Refused(409, "invalid_state")
            return 200, self._bulk(session, body)
        if action == "publish":
            if state != "review":
                raise _Refused(409, "invalid_state")
            if body.get("confirm") is not True:
                raise _Refused(422, "confirmation_required")
            if self._counts(session)["flagged_unresolved"]:
                raise _Refused(409, "flagged_items_unresolved")
            self._set(session, "published")
            return 200, session.view
        if action == "rollback":
            if state != "published":
                raise _Refused(409, "invalid_state")
            self._set(session, "rolled_back")
            return 200, session.view
        _, item_id, *verb = action.split("/")
        item = session.items.get(item_id)
        if item is None:
            raise _Refused(404, "item_not_found")
        if state != "review":
            raise _Refused(409, "invalid_state")
        if verb:
            return 200, self._undo(session, item)
        return 200, self._patch(session, item, body)

    def _create(self, base: str, body: dict[str, Any]) -> dict[str, Any]:
        limit = body.get("max_cost_usd")
        if not isinstance(limit, int | float) or limit <= 0:
            raise _Refused(422, "invalid_body")
        if limit > 5:
            raise _Refused(422, "max_cost_above_server_limit")
        parts = base.split("/")
        scope = "document" if parts[2] == "documents" else "group"
        group_id = parts[3] if scope == "group" else "simplybot"
        doc_id = parts[3] if scope == "document" else None
        # Atrapa nie zna grupy dokumentu; przy zakresie dokumentu liczy się ``doc_id``.
        if any(
            s.view["state"] in ACTIVE_STATES and s.view["doc_id"] == doc_id
            for s in self.sessions.values()
            if s.view["group_id"] == group_id
        ):
            raise _Refused(409, "session_active")
        sid = uuid.uuid4().hex
        now = _now()
        session = _Session(
            {
                "session_id": sid,
                "group_id": group_id,
                "scope": scope,
                "doc_id": doc_id,
                "state": "analyzing",
                "cost": {"spent_usd": 0.01, "limit_usd": float(limit)},
                "documents_total": 1,
                "failure": None,
                "plan": None,
                "progress": None,
                "created_at": now,
                "updated_at": now,
            }
        )
        session.steps.append(("ask", None))
        self.sessions[sid] = session
        return session.view

    def _set(self, session: _Session, state: str) -> None:
        session.view |= {"state": state, "updated_at": _now()}

    def _say(self, session: _Session, role: str, content: str, **extra: Any) -> dict[str, Any]:
        message = {
            "message_id": uuid.uuid4().hex,
            "role": role,
            "content": content,
            "created_at": _now(),
            **extra,
        }
        session.messages.append(message)
        return message

    def _emit(self, session: _Session, kind: str, item_id: str | None, **extra: Any) -> None:
        item = session.items.get(item_id) if item_id else None
        session.changes.append(
            {
                "seq": len(session.changes) + 1,
                "type": kind,
                "item_id": item_id,
                "item": deepcopy(item),
                "created_at": _now(),
                **extra,
            }
        )

    def _advance(self, session: _Session) -> None:
        if not session.steps:
            return
        step, data = session.steps.pop(0)
        if step == "ask" and session.view["cost"]["limit_usd"] < session.view["cost"]["spent_usd"]:
            # Limit poniżej kosztu analizy: jak w Raggerze, sesja kończy się błędem.
            session.view["failure"] = {
                "code": "cost_limit_reached",
                "message": "Wyczerpano limit kosztu sesji.",
            }
            self._set(session, "failed")
        elif step == "ask":
            self._say(
                session,
                "assistant",
                "Przejrzałem dokumenty. Znalazłem tabelę opłat bez nazwy konta w wierszach.",
                questions=[
                    {
                        "question_id": "q1",
                        "text": "Czy dopisać „Konto Testowe” do każdego wiersza?",
                        "kind": "yes_no",
                        "why": "Łatwiej będzie znaleźć opłatę dla konkretnego konta.",
                    }
                ],
                proposals=[
                    {
                        "proposal_id": "p1",
                        "label": "Tak, dopisz",
                        "answers": [{"question_id": "q1", "value": True}],
                        "request_plan": True,
                        "recommended": True,
                    },
                    {
                        "proposal_id": "p2",
                        "label": "Nie, zostaw",
                        "answers": [{"question_id": "q1", "value": False}],
                        "request_plan": True,
                        "recommended": False,
                    },
                ],
            )
            self._set(session, "awaiting_answers")
        elif step == "plan":
            session.view["plan"] = {
                "plan_id": "plan-1",
                "version": 1,
                "status": "draft",
                "summary": "Dopiszę nazwę konta do opłat i usunę powtórzony fragment.",
                "operations": [
                    {"op_id": "o1", "type": "add_context", "description": "Nazwa konta w opłatach"},
                    {"op_id": "o2", "type": "dedupe", "description": "Usunięcie powtórzeń"},
                ],
                "estimate": {
                    "cost_usd_min": 0.02,
                    "cost_usd_max": 0.05,
                    "duration_s": 60,
                    "items": 2,
                    "documents": 1,
                },
            }
            self._say(session, "assistant", "Przygotowałem plan. Sprawdź koszt i zdecyduj.")
            self._set(session, "awaiting_plan_approval")
        elif step == "item":
            session.items[data["item_id"]] = data
            self._emit(session, "item_added", data["item_id"], actor="assistant")
        elif step == "revise":
            item = session.items[data[0]]
            item |= {"text": data[1], "revision": item["revision"] + 1}
            self._emit(session, "item_updated", data[0], actor="assistant")
        elif step == "drop":
            self._emit(session, "source_dropped", None, reason="Powtórzony przypis")
        elif step == "review":
            self._set(session, "review")
        total = 4
        if session.view["state"] == "running":
            session.view["progress"] = {
                "documents_done": 0,
                "documents_total": 1,
                "items_done": len(session.items),
                "items_total": total,
            }
            session.view["updated_at"] = _now()

    def _post_message(self, session: _Session, body: dict[str, Any]) -> dict[str, Any]:
        if session.view["state"] not in ("awaiting_answers", "awaiting_plan_approval"):
            raise _Refused(409, "invalid_state")
        content, answers = body.get("content") or "", body.get("answers") or []
        if not content and not answers:
            raise _Refused(422, "empty_message")
        text = content or ", ".join(
            "tak" if a["value"] is True else "nie" if a["value"] is False else str(a["value"])
            for a in answers
        )
        message = self._say(session, "user", text, answers=answers)
        session.view["plan"] = None
        self._set(session, "planning")
        session.steps.append(("plan", None))
        return {"session": session.view, "message": message}

    def _approve(self, session: _Session, body: dict[str, Any]) -> dict[str, Any]:
        plan = session.view["plan"]
        if session.view["state"] != "awaiting_plan_approval" or plan is None:
            raise _Refused(409, "invalid_state")
        if body.get("plan_id") != plan["plan_id"]:
            raise _Refused(409, "plan_superseded")
        if (body.get("confirm_cost_usd") or 0) < plan["estimate"]["cost_usd_max"]:
            raise _Refused(422, "cost_not_confirmed")
        plan["status"] = "approved"
        self._set(session, "running")
        first = _item(
            "i1",
            "Opłata za kartę",
            "Opłata za kartę: 5 zł miesięcznie.",
            "Opłata za kartę: 5 zł miesięcznie.",
            flagged=False,
        )
        second = _item(
            "i2",
            "Wypłata z bankomatu",
            "Wypłata z obcego bankomatu: 5 zł.",
            "Konto Testowe. Wypłata z obcego bankomatu: 7 zł.",
            flagged=True,
        )
        unchanged = "Przelew krajowy: 0 zł."
        third = _item("i3", "Przelew krajowy", unchanged, unchanged, flagged=False)
        added = "Konto Testowe: opłaty dotyczą klientów indywidualnych."
        fourth = _item("i4", "Kogo dotyczy cennik", None, added, flagged=False)
        session.steps += [
            ("item", first),
            ("item", second),
            ("item", third),
            ("item", fourth),
            ("revise", ("i1", "Konto Testowe. Opłata za kartę: 5 zł miesięcznie.")),
            ("drop", None),
            ("review", None),
        ]
        return session.view

    def _counts(self, session: _Session) -> dict[str, int]:
        items = list(session.items.values())
        flagged = [i for i in items if i["verification"]["status"] == "flagged"]
        by = {s: sum(i["status"] == s for i in items) for s in ("pending", "accepted", "rejected")}
        return {
            "total": len(items),
            **by,
            "regenerating": 0,
            "flagged": len(flagged),
            "flagged_unresolved": sum(i["status"] == "pending" for i in flagged),
        }

    def _patch(
        self, session: _Session, item: dict[str, Any], body: dict[str, Any]
    ) -> dict[str, Any]:
        base = body.get("base_revision")
        if base is not None and base != item["revision"]:
            raise _Refused(409, "revision_conflict")
        before = deepcopy(item)
        kind = "item_updated"
        if "text" in body:
            item |= {"original_text": item["text"], "text": body["text"], "edited": True}
        elif "comment" in body:
            item["text"] = f"{item['text']} (poprawione: {body['comment']})"
        elif "status" in body:
            item["status"] = body["status"]
            kind = "item_status"
        else:
            raise _Refused(422, "invalid_body")
        item["revision"] += 1
        session.history.setdefault(item["item_id"], []).append(before)
        self._emit(session, kind, item["item_id"], actor="user")
        return item

    def _bulk(self, session: _Session, body: dict[str, Any]) -> dict[str, Any]:
        """Jak Ragger: pomija nierozstrzygnięte inaczej niż ``pending`` i flagi bez zgody."""
        ids, include = body.get("item_ids"), body.get("include_flagged") is True
        if not isinstance(ids, list) or body.get("status") != "accepted":
            raise _Refused(422, "invalid_body")
        updated: list[str] = []
        skipped: list[dict[str, str]] = []
        for item_id in ids:
            item = session.items.get(item_id)
            if item is None:
                skipped.append({"item_id": item_id, "reason": "item_not_found"})
            elif item["status"] != "pending":
                skipped.append({"item_id": item_id, "reason": "not_pending"})
            elif item["verification"]["status"] == "flagged" and not include:
                skipped.append({"item_id": item_id, "reason": "flagged"})
            else:
                self._patch(session, item, {"status": "accepted"})
                updated.append(item_id)
        return {"updated": updated, "skipped": skipped}

    def _undo(self, session: _Session, item: dict[str, Any]) -> dict[str, Any]:
        history = session.history.get(item["item_id"])
        if not history:
            raise _Refused(409, "nothing_to_undo")
        revision = item["revision"] + 1
        item.clear()
        item |= history.pop() | {"revision": revision}
        self._emit(session, "item_updated", item["item_id"], actor="user", undo=True)
        return item
