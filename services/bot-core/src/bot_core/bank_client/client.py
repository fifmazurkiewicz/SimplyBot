"""Port i klienci mock-banku: zawsze z X-Persona-Id (ADR 0001 §4)."""

from __future__ import annotations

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
        headers = {
            "Authorization": f"Bearer {self._token}",
            "X-Conversation-Id": conversation_id,
            "X-Persona-Id": persona_id,
        }
        try:
            response = await self._http.post(
                f"{self._base_url}{path}",
                json=body or {},
                headers=headers,
                timeout=self._timeout_s,
            )
        except httpx.HTTPError as exc:
            raise ToolCallError("mock-bank transport error") from exc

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


class FakeBankClient:
    """Lokalny stub list_cards bez sieci (jak FakeKnowledgeClient)."""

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

    async def call_tool(
        self,
        name: str,
        *,
        conversation_id: str,
        persona_id: str,
        body: dict[str, Any] | None = None,
        phase: str | None = None,
    ) -> ToolResult:
        del conversation_id, body, phase  # stub odczytu
        if name != "list_cards":
            return ToolResult(ok=False, error={"code": "not_found"})
        cards = self._CARDS.get(persona_id)
        if cards is None:
            return ToolResult(ok=False, error={"code": "not_found"})
        return ToolResult(ok=True, data={"cards": [dict(c) for c in cards]})
