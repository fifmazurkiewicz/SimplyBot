"""Wspólny limit kosztu (USD) liczony z `usage.cost` dla bota i rozmówcy."""

import threading
from decimal import Decimal

from bot_core.openrouter import OpenRouterError


class BudgetExceeded(OpenRouterError):
    """Podklasa OpenRouterError: klasyfikator bota obsłuży ją jak zwykły błąd dostawcy."""


class CostBudget:
    def __init__(self, limit: Decimal) -> None:
        if limit <= 0:
            raise ValueError("budget limit must be positive")
        self.limit = limit
        self.spent = Decimal(0)
        self._reserved = Decimal(0)
        self._lock = threading.Lock()

    @property
    def exhausted(self) -> bool:
        return self.spent >= self.limit

    def reserve(self, amount: Decimal) -> None:
        with self._lock:
            if self.spent + self._reserved + amount > self.limit:
                raise BudgetExceeded("budget prevents next request")
            self._reserved += amount

    def settle(self, cost: Decimal) -> None:
        with self._lock:
            self._reserved = Decimal(0)
            self.spent += cost
