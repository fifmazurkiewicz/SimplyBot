"""Wspólny limit kosztu (USD) liczony z `usage.cost` dla bota i rozmówcy."""

import threading
from decimal import Decimal

from bot_core.openrouter import OpenRouterError


class BudgetExceeded(OpenRouterError):
    """Podklasa OpenRouterError: klasyfikator bota obsłuży ją jak zwykły błąd dostawcy."""


class CostBudget:
    def __init__(self, limit: Decimal) -> None:
        if not limit.is_finite() or limit <= 0:
            raise ValueError("budget limit must be positive")
        self.limit = limit
        self.spent = Decimal(0)
        self._reserved = Decimal(0)
        self._lock = threading.Lock()
        self._blocked = False

    @property
    def exhausted(self) -> bool:
        with self._lock:
            return self._blocked or self.spent >= self.limit or self._reserved > 0

    @property
    def unsettled(self) -> bool:
        with self._lock:
            return self._reserved > 0

    def reserve(self, amount: Decimal) -> None:
        if not amount.is_finite() or amount <= 0:
            raise BudgetExceeded("invalid reservation")
        with self._lock:
            if self._blocked:
                raise BudgetExceeded("evaluation stopped after budget refusal")
            if self._reserved > 0:
                raise BudgetExceeded("unsettled request; evaluation stopped")
            if self.spent + self._reserved + amount > self.limit:
                self._blocked = True
                raise BudgetExceeded("budget prevents next request")
            self._reserved += amount

    def settle(self, cost: Decimal) -> None:
        with self._lock:
            self._reserved = Decimal(0)
            self.spent += cost
