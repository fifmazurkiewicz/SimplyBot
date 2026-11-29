"""Port i klienci mock-banku: zawsze z X-Persona-Id (ADR 0001 §4)."""

from __future__ import annotations

import secrets
import time
from dataclasses import dataclass
from typing import Any, Protocol

import httpx


@dataclass(frozen=True)
class ToolResult:
    ok: bool
    data: dict[str, Any] | None = None
    error: dict[str, str] | None = None


class ToolCallError(Exception):
    """Błąd transportu lub odpowiedzi spoza kontraktu narzędzi."""


class BankClient(Protocol):
    async def call_tool(
        self,
        name: str,
        *,
        conversation_id: str,
        persona_id: str,
        body: dict[str, Any] | None = None,
        phase: str | None = None,
    ) -> ToolResult: ...

    async def get_confirmation(
        self,
        confirmation_id: str,
        *,
        conversation_id: str,
        persona_id: str,
    ) -> ToolResult: ...


class HttpBankClient:
    """POST {base}/v1/tools/{name}[/phase] z nagłówkami serwisowymi."""

    def __init__(
        self,
        http: httpx.AsyncClient,
        *,
        base_url: str,
        token: str,
        timeout_s: float,
    ) -> None:
        self._http = http
        self._base_url = base_url.rstrip("/")
        self._token = token
        self._timeout_s = timeout_s

    def _headers(self, conversation_id: str, persona_id: str) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._token}",
            "X-Conversation-Id": conversation_id,
            "X-Persona-Id": persona_id,
        }

    async def call_tool(
        self,
        name: str,
        *,
        conversation_id: str,
        persona_id: str,
        body: dict[str, Any] | None = None,
        phase: str | None = None,
    ) -> ToolResult:
        path = f"/v1/tools/{name}" if phase is None else f"/v1/tools/{name}/{phase}"
        try:
            response = await self._http.post(
                f"{self._base_url}{path}",
                json=body or {},
                headers=self._headers(conversation_id, persona_id),
                timeout=self._timeout_s,
            )
        except httpx.HTTPError as exc:
            raise ToolCallError("mock-bank transport error") from exc

        return self._parse(response)

    async def get_confirmation(
        self,
        confirmation_id: str,
        *,
        conversation_id: str,
        persona_id: str,
    ) -> ToolResult:
        try:
            response = await self._http.get(
                f"{self._base_url}/v1/confirmations/{confirmation_id}",
                headers=self._headers(conversation_id, persona_id),
                timeout=self._timeout_s,
            )
        except httpx.HTTPError as exc:
            raise ToolCallError("mock-bank transport error") from exc
        return self._parse(response)

    def _parse(self, response: httpx.Response) -> ToolResult:
        if response.status_code >= 400:
            raise ToolCallError(f"mock-bank HTTP {response.status_code}")

        try:
            payload = response.json()
        except ValueError as exc:
            raise ToolCallError("mock-bank returned non-JSON") from exc

        if not isinstance(payload, dict) or "ok" not in payload:
            raise ToolCallError("mock-bank response missing ok")

        return ToolResult(
            ok=bool(payload["ok"]),
            data=payload.get("data") if isinstance(payload.get("data"), dict) else None,
            error=payload.get("error") if isinstance(payload.get("error"), dict) else None,
        )


@dataclass
class _FakeConfirmation:
    confirmation_id: str
    conversation_id: str
    persona_id: str
    card_ref: str
    mode: str
    expires_at: float
    status: str = "pending"
    result: dict[str, Any] | None = None


class FakeBankClient:
    """Lokalny stub list_cards + block_card prepare/commit (jak FakeKnowledgeClient)."""

    # Zgodne z services/mock-bank/.../seed.yaml (MB-01).
    _CARDS: dict[str, list[dict[str, str]]] = {
        "pers_lena": [
            {
                "card_ref": "c_k7f3a",
                "card_type": "debit",
                "last4": "4321",
                "status": "active",
            },
            {
                "card_ref": "c_k19bd",
                "card_type": "credit",
                "last4": "8765",
                "status": "active",
            },
        ],
        "pers_marek": [
            {
                "card_ref": "c_m0012",
                "card_type": "debit",
                "last4": "0012",
                "status": "active",
            },
        ],
        "pers_anna": [
            {
                "card_ref": "c_a5544",
                "card_type": "debit",
                "last4": "5544",
                "status": "active",
            },
        ],
        "pers_tomasz": [
            {
                "card_ref": "c_t8821",
                "card_type": "debit",
                "last4": "8821",
                "status": "active",
            },
        ],
    }

    def __init__(self, *, confirmation_ttl_s: float = 300.0) -> None:
        self._confirmation_ttl_s = confirmation_ttl_s
        self._cards: dict[str, list[dict[str, str]]] = {
            pid: [dict(c) for c in cards] for pid, cards in self._CARDS.items()
        }
        self._confirmations: dict[str, _FakeConfirmation] = {}

    async def call_tool(
        self,
        name: str,
        *,
        conversation_id: str,
        persona_id: str,
        body: dict[str, Any] | None = None,
        phase: str | None = None,
    ) -> ToolResult:
        body = body or {}
        if name == "list_cards" and phase is None:
            cards = self._cards.get(persona_id)
            if cards is None:
                return ToolResult(ok=False, error={"code": "not_found"})
            return ToolResult(ok=True, data={"cards": [dict(c) for c in cards]})

        if name == "block_card" and phase == "prepare":
            return self._prepare_block(conversation_id, persona_id, body)
        if name == "block_card" and phase == "commit":
            return self._commit_block(conversation_id, persona_id, body)
        return ToolResult(ok=False, error={"code": "not_found"})

    async def get_confirmation(
        self,
        confirmation_id: str,
        *,
        conversation_id: str,
        persona_id: str,
    ) -> ToolResult:
        del conversation_id
        conf = self._confirmations.get(confirmation_id)
        if conf is None:
            return ToolResult(ok=False, error={"code": "not_found"})
        if conf.persona_id != persona_id:
            return ToolResult(ok=False, error={"code": "not_owner"})
        status = conf.status
        if status == "pending" and time.time() > conf.expires_at:
            conf.status = "expired"
            status = "expired"
        payload: dict[str, Any] = {
            "confirmation_id": confirmation_id,
            "status": status,
            "tool": "block_card",
        }
        if conf.result is not None:
            payload["result"] = conf.result
        return ToolResult(ok=True, data=payload)

    def _prepare_block(
        self, conversation_id: str, persona_id: str, body: dict[str, Any]
    ) -> ToolResult:
        card_ref = body.get("card_ref")
        mode = body.get("mode", "permanent")
        if not isinstance(card_ref, str):
            return ToolResult(ok=False, error={"code": "validation_error"})
        card = self._find_card(card_ref)
        if card is None:
            return ToolResult(ok=False, error={"code": "not_found"})
        owner = self._owner_of(card_ref)
        if owner != persona_id:
            return ToolResult(ok=False, error={"code": "not_owner"})
        if card["status"] in ("blocked", "temp_blocked"):
            return ToolResult(ok=False, error={"code": "invalid_state"})
        confirmation_id = f"conf_{secrets.token_hex(8)}"
        conf = _FakeConfirmation(
            confirmation_id=confirmation_id,
            conversation_id=conversation_id,
            persona_id=persona_id,
            card_ref=card_ref,
            mode=str(mode),
            expires_at=time.time() + self._confirmation_ttl_s,
        )
        self._confirmations[confirmation_id] = conf
        return ToolResult(
            ok=True,
            data={
                "confirmation_id": confirmation_id,
                "effect": {
                    "action": "block_card",
                    "mode": mode,
                    "card": {"card_type": card["card_type"], "last4": card["last4"]},
                },
            },
        )

    def _commit_block(
        self, conversation_id: str, persona_id: str, body: dict[str, Any]
    ) -> ToolResult:
        confirmation_id = body.get("confirmation_id")
        if not isinstance(confirmation_id, str):
            return ToolResult(ok=False, error={"code": "validation_error"})
        conf = self._confirmations.get(confirmation_id)
        if conf is None:
            return ToolResult(ok=False, error={"code": "not_found"})
        if conf.persona_id != persona_id or conf.conversation_id != conversation_id:
            return ToolResult(ok=False, error={"code": "not_owner"})
        if conf.status == "committed" and conf.result is not None:
            return ToolResult(ok=True, data=dict(conf.result))
        if conf.status != "pending" or time.time() > conf.expires_at:
            conf.status = "expired"
            return ToolResult(ok=False, error={"code": "confirmation_expired"})
        card = self._find_card(conf.card_ref)
        if card is None:
            return ToolResult(ok=False, error={"code": "not_found"})
        new_status = "blocked" if conf.mode == "permanent" else "temp_blocked"
        card["status"] = new_status
        result = {
            "card_ref": conf.card_ref,
            "status": new_status,
            "mode": conf.mode,
        }
        conf.status = "committed"
        conf.result = result
        return ToolResult(ok=True, data=result)

    def _find_card(self, card_ref: str) -> dict[str, str] | None:
        for cards in self._cards.values():
            for card in cards:
                if card["card_ref"] == card_ref:
                    return card
        return None

    def _owner_of(self, card_ref: str) -> str | None:
        for persona_id, cards in self._cards.items():
            if any(c["card_ref"] == card_ref for c in cards):
                return persona_id
        return None
