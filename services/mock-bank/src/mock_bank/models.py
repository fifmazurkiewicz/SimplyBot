"""Modele kontraktu narzędzi mock-bank (ADR 0001 §4)."""

from typing import Any, Literal

from pydantic import BaseModel, Field

CardStatus = Literal["active", "temp_blocked", "blocked", "inactive"]
BlockMode = Literal["permanent", "temporary"]
ConfirmationStatus = Literal["pending", "committed", "expired"]


class ToolResponse(BaseModel):
    ok: bool
    data: dict[str, Any] | None = None
    error: dict[str, str] | None = None


class CardSummary(BaseModel):
    card_ref: str
    card_type: Literal["debit", "credit"]
    last4: str = Field(pattern=r"^\d{4}$")
    status: CardStatus


class ListCardsData(BaseModel):
    cards: list[CardSummary]


class BlockCardPrepareRequest(BaseModel):
    card_ref: str
    mode: BlockMode


class BlockCardEffect(BaseModel):
    action: Literal["block_card"] = "block_card"
    mode: BlockMode
    card: dict[str, str]


class BlockCardPrepareData(BaseModel):
    confirmation_id: str
    effect: BlockCardEffect


class BlockCardCommitRequest(BaseModel):
    confirmation_id: str


class BlockCardCommitData(BaseModel):
    card_ref: str
    status: CardStatus
    mode: BlockMode


class ConfirmationView(BaseModel):
    confirmation_id: str
    status: ConfirmationStatus
    tool: str
    result: dict[str, Any] | None = None


class AuditEntry(BaseModel):
    id: int
    created_at: str
    conversation_id: str
    customer_id: str
    tool: str
    phase: Literal["read", "prepare", "commit"]
    params: dict[str, Any]
    outcome: str


class AccountRefRequest(BaseModel):
    account_ref: str


class ListTransactionsRequest(BaseModel):
    account_ref: str
    limit: int = Field(default=5, ge=1, le=20)


class FindTransactionsRequest(BaseModel):
    account_ref: str | None = None
    amount_minor: int | None = Field(default=None, gt=0)
    counterparty: str | None = Field(default=None, max_length=60)
    limit: int = Field(default=5, ge=1, le=20)


class SendPasswordResetPrepareRequest(BaseModel):
    channel: Literal["email", "sms"]


class ProtectiveLockPrepareRequest(BaseModel):
    reason: Literal["fraud_report", "suspicious_transaction"]
    transaction_ref: str | None = None
    card_ref: str | None = None
